"""Kotib rejimi: ovoz Gemini'ga bormaydi, raqamlar yashiriladi, dori nomi faqat so'raladi."""
import io
import json
import urllib.error
from types import SimpleNamespace

import pytest

from core.services import stt
from core.services.dose_check import ungrounded_doses, words_to_numbers
from core.services.drug_check import _names, med_flags, suggest
from core.services.llm import GeminiLLM, LLMError
from core.services.scribe_style import checks
from core.services.secure import mask_ids_in_text
from core.services.sinov import SCENARIOS
from core.services.spoken_ids import MARK, extract, find

SAID = ("pasportim a be bir ikki uch to'rt besh olti yetti. telefonim to'qson bir yuz yigirma uch qirq besh oltmish "
        "yetti. bosim bir yuz yigirma ga sakson. gastrit. amiprazol yigirma mg, kuniga bir marta, o'n to'rt kun.")


class Client:
    def __init__(self, data):
        self.calls, self.models = [], self
        self.data = data

    def generate_content(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(text=json.dumps(self.data), usage_metadata=None)


@pytest.fixture
def kotib(monkeypatch):
    monkeypatch.setenv("SCRIBE_STT", "kotib")
    monkeypatch.setattr(stt, "transcribe", lambda audio: SAID)


def _llm(data=None):
    c = Client(data or {"diagnosis": "Gastrit", "patient_passport": "XX0000000",
                        "medications": [{"name": "Amiprazol", "dose": "20 mg", "how": "", "duration": ""}]})
    return GeminiLLM(model="m", client=c, sleep=lambda s: None, fallback_models=[]), c


def test_audio_and_ids_never_reach_gemini(kotib):
    llm, c = _llm()
    r = llm.scribe(audio_bytes=b"OVOZ", mime_type="audio/wav")
    contents = c.calls[0]["contents"]
    assert len(contents) == 1 and isinstance(contents[0], str)      # audio bo'lagi yo'q
    assert "besh olti yetti" not in contents[0] and "qirq besh" not in contents[0]
    assert contents[0].count(MARK) == 3                              # 2 ta yashirilgan + izohdagi belgi
    assert "yigirma mg" in contents[0] and "bir yuz yigirma ga sakson" in contents[0]
    assert "transcript" not in c.calls[0]["config"].response_json_schema["properties"]
    assert r["transcript_raw"] == SAID and "besh olti yetti" not in r["transcript"]
    assert r["patient_passport"].endswith("1234567") and "XX" not in r["patient_passport"]


def test_kotib_down_does_not_fall_back_to_gemini(monkeypatch):
    monkeypatch.setenv("SCRIBE_STT", "kotib")

    def down(*a, **k):
        raise urllib.error.URLError("yopiq")
    with pytest.raises(stt.STTError):
        stt.transcribe(b"x", opener=down)
    monkeypatch.setattr(stt.urllib.request, "urlopen", down)
    monkeypatch.setattr(stt, "transcribe", lambda a, t=stt.transcribe: t(a, opener=down))
    llm, c = _llm()
    with pytest.raises(LLMError):
        llm.scribe(audio_bytes=b"OVOZ", mime_type="audio/wav")
    assert c.calls == []


def test_silence_gives_empty_transcript_without_gemini(monkeypatch):
    monkeypatch.setenv("SCRIBE_STT", "kotib")
    monkeypatch.setattr(stt, "transcribe", lambda a: "")
    llm, c = _llm()
    assert llm.scribe(audio_bytes=b"x")["transcript"] == "" and c.calls == []


def test_default_mode_still_sends_audio(monkeypatch):
    monkeypatch.delenv("SCRIBE_STT", raising=False)
    llm, c = _llm()
    llm.scribe(audio_bytes=b"x", mime_type="audio/wav")
    assert len(c.calls[0]["contents"]) == 2 and "transcript" in c.calls[0]["config"].response_json_schema["properties"]


def test_stt_client_reads_text():
    def ok(req, timeout):
        assert req.get_header("Content-type") == "application/octet-stream" and req.data == b"x"
        return io.BytesIO(json.dumps({"text": " salom "}).encode())
    assert stt.transcribe(b"x", opener=ok) == "salom"


def test_medical_numbers_are_not_masked():
    for s in SCENARIOS:
        t = " ".join(x for _, x in s["lines"])
        assert mask_ids_in_text(t) == t
    for t in ("Bosim bir yuz oltmish, yuz, sakson sakkiz", "ikki uch kun, kuniga besh olti marta", "ikki yuz ellik mg"):
        assert mask_ids_in_text(t) == t


@pytest.mark.parametrize("text,key,value", [
    ("pasportim ab bir ikki uch to'rt besh olti yetti", "patient_passport", "AB1234567"),
    ("Pasport seriyasi A B, bir yuz yigirma uch, qirq besh, oltmish yetti.", "patient_passport", "AB1234567"),
    ("pasportim a bir ikki uch to'rt besh olti yetti", "patient_passport", "??1234567"),
    ("jshshir uch bir ikki nol uch to'qqiz besh bir ikki uch to'rt besh olti yetti", "patient_pinfl", "31203951234567"),
])
def test_ids_extracted_locally(text, key, value):
    assert extract(text)[key] == value


def test_phone_split():
    assert find("telefonim to'qson bir yuz yigirma uch qirq besh oltmish yetti")[0][4] == "901234567"


def test_decimal_words():
    assert 38.5 in words_to_numbers("harorat o'ttiz sakkiz butun besh")
    assert ungrounded_doses([{"name": "Bisoprolol", "dose": "2.5 mg"}], "bisoprolol ikki yarim milligramm") == []
    assert ungrounded_doses([{"name": "Bisoprolol", "dose": "25 mg"}], "bisoprolol ikki yarim milligramm")


@pytest.mark.parametrize("wrong,right", [("Amiprazol", "Omeprazol"), ("Amiprazo", "Omeprazol"), ("Ameprazol", "Omeprazol"),
                                         ("Setrezin", "Setirizin"), ("Medformin", "Metformin")])
def test_misheard_names_are_asked(wrong, right):
    assert suggest(wrong) == [right]


def test_correct_and_unknown_names_stay_silent():
    for n in ("Omeprazol", "Amoxicillin", "Амброксол", "Paracetamol", "Vitamin D3", "Amoksiklav 625", "Yangibrend", "", "D3"):
        assert suggest(n) == [], n
    for n in _names().values():
        assert suggest(n) == [], n


def test_name_is_never_changed_only_flagged():
    meds = [{"name": "Medformin", "dose": "500 mg"}]
    assert med_flags(meds) == [{"index": 0, "name": "Medformin", "suggest": ["Metformin"]}]
    assert any("Metformin demoqchimisiz?" in c for c in checks({"medications": meds}))
    assert meds[0]["name"] == "Medformin"


def test_name_silently_fixed_by_ai_is_reported(monkeypatch):
    data = {"medications": [{"name": "Omeprazol", "dose": "20 mg"}], "transcript": "gastrit. amiprazo yigirma mg"}
    assert not any("eshitilmadi" in c for c in checks(data))          # Gemini rejimi o'zgarmagan
    monkeypatch.setenv("SCRIBE_STT", "kotib")
    assert any("«Omeprazol» — ovozda aynan" in c for c in checks(data))
    for said in ("omeprazol yigirma mg", "Omeprazolni iching"):
        assert not any("eshitilmadi" in c for c in checks({**data, "transcript": said}))
