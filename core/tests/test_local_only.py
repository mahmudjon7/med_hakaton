"""Gemini muzlatilgan rejim: internet klienti umuman ochilmaydi, kichik model xatolarini qoidalar to'sadi."""
import json

import pytest
from google.genai import types

from core.services import llm as llm_mod
from core.services import local_llm, local_scribe, stt
from core.services.llm import GeminiLLM
from core.services.number_text import digits_text, find_vitals
from core.services.scribe_style import checks

EMPTY = {k: "" for k in local_scribe.FIELDS} | {"medications": [], "tests_ordered": [], "allergies": ""}


def med(name, dose="", how="", duration=""):
    return {"name": name, "dose": dose, "how": how, "duration": duration}


def run(text, **data):
    return local_scribe.fill(text, chat=lambda msgs, **kw: {"content": json.dumps({**EMPTY, **data})})


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setenv("GEMINI_FROZEN", "1")
    monkeypatch.setattr(llm_mod.genai, "Client", lambda *a, **k: pytest.fail("Gemini klienti ochildi"))


def test_frozen_never_opens_gemini(frozen, settings, monkeypatch):
    settings.GEMINI_API_KEY = settings.GEMINI_API_KEYS = "haqiqiy-kalit"
    seen = []
    monkeypatch.setattr(stt, "transcribe", lambda a: "pasportim ab bir ikki uch to'rt besh olti yetti. gastrit. omeprazol yigirma mg")
    monkeypatch.setattr(local_scribe.fill, "__defaults__", ("", lambda msgs, **kw: seen.append(msgs) or {
        "content": json.dumps({**EMPTY, "diagnosis": "Gastrit", "medications": [med("Omeprazol", "20 mg")]})}))
    r = GeminiLLM().scribe(audio_bytes=b"OVOZ", mime_type="audio/wav")
    assert r["medications"][0]["dose"] == "20 mg" and r["icd10"] == "K29.7"
    assert r["patient_passport"] == "AB1234567" and "besh olti" not in seen[0][-1]["content"]
    assert stt.own_stt()


def test_patient_chat_is_off_and_names_103(frozen, monkeypatch):
    from types import SimpleNamespace
    from core.services.chat import ChatService
    monkeypatch.setattr(local_llm, "ollama_chat", lambda *a, **k: pytest.fail("chat modelga ketdi"))
    r = ChatService().handle(SimpleNamespace(service_ok=True, phone="+998 71 200 00 00", name="K"), "web", "u", "salom")
    assert "+998 71 200 00 00" in r["reply"] and "103" in r["reply"] and r["booking"] is None


def test_frozen_report_ignores_other_local_address(frozen, monkeypatch):
    from core.services import text_ai
    monkeypatch.setenv("AI_PROVIDER", "local")
    monkeypatch.setenv("LOCAL_AI_URL", "https://boshqa.example/v1")
    assert not isinstance(text_ai.get_writer(), text_ai.LocalLLM)


def test_cloud_models_are_refused(monkeypatch):
    for k, v in (("LOCAL_LLM_MODEL", "gpt-oss:120b-cloud"), ("LOCAL_LLM_URL", "https://ollama.com")):
        with monkeypatch.context() as m:
            m.setenv(k, v)
            with pytest.raises(local_llm.LocalLLMError):
                local_llm.ollama_chat([], opener=lambda *a, **k: pytest.fail("so'rov ketdi"))


def test_chat_tools_work_through_local_client():
    seen = {}

    def chat(messages, **kw):
        seen.update(kw, messages=messages)
        return {"content": json.dumps({"action": "find_free_slots", "args": {"specialty_id": 1}})}
    llm = GeminiLLM(model="m", clients=[local_llm.OllamaClient(chat)], fallback_models=[])
    hist = [types.Content(role="user", parts=[types.Part(text="salom")]),
            types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="list_specialties", args={}))]),
            types.Content(role="user", parts=[types.Part.from_function_response(name="list_specialties", response={"result": []})])]
    r = llm.generate(hist, "tizim")
    assert r.function_calls[0].name == "find_free_slots" and r.candidates[0].content.parts[0].function_call
    assert [m["role"] for m in seen["messages"]] == ["system", "user", "assistant", "user"]
    actions = {s["properties"]["action"]["enum"][0] for s in seen["schema"]["anyOf"]}
    assert actions >= {"find_free_slots", "save_patient_info", "reply"}


@pytest.mark.parametrize("said,want", [
    ("bosim bir yuz yigirma ga sakson", "bosim 120 ga 80"), ("bosim yuz oltmish ga yuz.", "bosim 160 ga 100."),
    ("harorat o'ttiz sakkiz butun besh", "harorat 38.5"), ("bir ming besh yuz mg", "1500 mg"), ("bir yarim tabletka", "1.5 tabletka"),
    ("yuzimda toshma, bir oz qichiydi", "yuzimda toshma, bir oz qichiydi"), ("to'qson uch kilogramm", "93 kilogramm"),
])
def test_number_words(said, want):
    assert digits_text(said) == want


def test_vitals_skip_home_readings_and_conditions():
    v = find_vitals("qon bosimim uyda 170 ga chiqdi. bosim 155 ga 95. harorat 38.5 dan oshsa iching. puls 72")
    assert v["bp"].startswith("155/95") and v["temp"] == "" and v["pulse"].startswith("72")


def test_invented_things_are_dropped():
    r = run("boshim aylanadi. rangingiz oqargan. tahlil topshiring.", diagnosis="Anemiya (taxmin)", medications=[med("Ferrum", "100 mg")])
    assert r["diagnosis"] == "" and r["icd10"] == "" and r["medications"] == [] and "Ferrum" in r["local_notes"][0]


def test_dose_comes_from_speech_not_model():
    r = run("amlodipin besh minglik gramm, kuniga bir marta", medications=[med("Amlodipin", "5000 mg")])
    assert r["medications"][0]["dose"].startswith("5 ")


def test_missing_drug_and_duration_are_reported():
    r = run("bu angina. amoksitsillin 500 mg, 7 kun. regidron 50 millilitr", medications=[med("Amoksitsillin", "500 mg", "", "10 kun")])
    assert r["medications"][0]["duration"] == "" and any("regidron" in n for n in r["local_notes"])
    assert any("regidron" in c for c in checks(r))


def test_patients_own_drug_is_not_prescribed():
    assert run("ha, metformin ichyapman. hammasi joyida", medications=[med("Metformin")])["medications"] == []


def test_return_visit_is_not_a_duration():
    r = run("omeprazol 20 mg ertalab. 2 haftadan keyin keling", medications=[med("Omeprazol", "20 mg", "", "2 haftadan keyin")])
    assert r["medications"][0]["duration"] == "" and "muddati" in r["local_notes"][0]


def test_advice_is_not_history_and_lost_lab_value_is_reported():
    said = "bir oydan beri suv ko'p ichaman. och qoringa qand 9.2. metformin 500 mg, kuniga 2 marta. har kuni 30 daqiqa yuring"
    r = run(said, history="1 oydan beri. Metformin 500 mg ichgan. Har kuni 30 daqiqa yurgan.", medications=[med("Metformin", "500 mg")])
    assert r["history"] == "1 oydan beri." and any("9.2" in n for n in r["local_notes"])
    r = run("oldin metformin ichaman. endi metformin 1000 mg, kuniga 1 marta", history="Metformin ichadi.", medications=[med("Metformin", "1000 mg")])
    assert r["history"] == "Metformin ichadi."


def test_misheard_pressure_is_reported_not_silent():
    r = run("bosin bir yuz yigirma ga sakson. gastrit", diagnosis="Gastrit")
    assert r["vitals"]["bp"] or any("120 ga 80" in n for n in r["local_notes"])
    r = run("bosim bir yuz yigirma ga sakson. gastrit", diagnosis="Gastrit")
    assert r["vitals"]["bp"].startswith("120/80") and not r["local_notes"]


def test_partial_passport_is_not_written():
    from core.services import spoken_ids
    assert spoken_ids.extract("pasportim a a olti yetti")["patient_passport"] == ""


def test_guess_mark_follows_doctor():
    assert run("pnevmoniyaga shubha bor", diagnosis="Pnevmoniya")["diagnosis"] == "Pnevmoniya (taxmin)"
    assert run("gastrit. omeprazol", diagnosis="Gastrit (taxmin)")["diagnosis"] == "Gastrit"
    assert run("ikki yil oldin gastrit deyishgan.")["diagnosis"] == ""
    assert run("bu o'tkir otit.")["icd10"] == "H66.9"
