"""Pasport/JSHSHIR (ovozdan), shifrlash, niqoblash va o'qitish uchun audio saqlash."""
import datetime as dt
import json

import pytest
from django.core.management import call_command
from django.db import connection

from core.models import DoctorBotKey, ScribeAudio, VisitNote
from core.services import audio_store
from core.services.scribe_style import checks
from core.services.secure import mask, mask_ids_in_text, normalize_passport, normalize_pinfl, pinfl_info
from core.tests.test_bot_doctor import H, env, link, send_audio  # noqa: F401  (fixture)

PINFL = "31503800123456"   # 15.03.1980, erkak (1-raqam 3)
AUDIO = b"OggS" + bytes(range(256)) * 20


def test_normalize_and_pinfl_structure():
    assert normalize_passport("ав 123-45-67") == "AB1234567"   # kirill -> lotin, bo'shliq/chiziqcha yo'q
    assert normalize_pinfl("3150 3800 1234 56") == PINFL
    born, sex = pinfl_info(PINFL)
    assert born == dt.date(1980, 3, 15) and sex == "erkak"
    assert pinfl_info("41503800123456")[1] == "ayol"
    assert pinfl_info("33213800123456") is None   # 32-kun — yo'q sana
    assert pinfl_info("123") is None
    assert mask("AB1234567") == "AB*****67"


def test_transcript_ids_are_masked():
    t = "Shifokor: pasportingiz AB 1234567, JSHSHIR 3150 3800 1234 56.\nBemor: bosim 160/100."
    m = mask_ids_in_text(t)
    assert "1234567" not in m and "3800" not in m and "160/100" in m and m.count("[raqam yashirildi]") == 2


def test_identity_checks():
    ok = {"patient_passport": "AB1234567", "patient_pinfl": PINFL, "patient_birth": "15.03.1980",
          "patient_gender": "erkak"}
    assert checks(ok) == []
    bad = {"patient_passport": "AB12?4567", "patient_pinfl": PINFL, "patient_birth": "16.03.1980",
           "patient_gender": "ayol"}
    text = " ".join(checks(bad))
    assert "Pasport" in text and "tug'ilgan sana 15.03.1980" in text and "«erkak»" in text
    assert any("JSHSHIR «3150»" in c for c in checks({"patient_pinfl": "3150"}))


def _fake_with_ids(env):
    orig = env["fake"].scribe

    def scribe(**kw):
        r = orig(**kw)
        raw = "Shifokor: pasport AB 1234567, JSHSHIR 3150 3800 1234 56.\nBemor: boshim og'riyapti."
        r.update(patient_passport="AB1234567", patient_pinfl=PINFL, patient_birth="15.03.1980",
                 patient_gender="erkak", transcript=mask_ids_in_text(raw), transcript_raw=raw)
        return r
    env["fake"].scribe = scribe


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIO_STORE_DIR", str(tmp_path))
    return tmp_path


def _linked(client, env):
    key = DoctorBotKey.issue(env["doc"])
    assert link(client, env["ca"], "777", key.code)["ok"]


def test_bot_ids_encrypted_masked_and_in_json(client, env, store):  # noqa: F811
    _fake_with_ids(env)
    _linked(client, env)
    data = send_audio(client, env["ca"], "777").json()
    note = VisitNote.objects.get(pk=data["note_id"])
    assert note.patient_passport == "AB1234567" and note.patient_pinfl == PINFL
    # Bazada shifrlangan
    with connection.cursor() as c:
        c.execute("SELECT patient_passport, patient_pinfl FROM core_visitnote WHERE id=%s", [note.pk])
        raw_pass, raw_pinfl = c.fetchone()
    assert raw_pass.startswith("enc1:") and "1234567" not in raw_pass and PINFL not in raw_pinfl
    # Telegram xabarida yashirin, ko'rinadigan transkriptda ham
    assert "AB*****67" in data["summary"] and "1234567" not in data["summary"] and PINFL not in data["summary"]
    assert "1234567" not in note.transcript and "1234567" not in json.dumps(note.ai_draft)
    # JSON faylda to'liq (shifokor shu uchun o'qidi)
    q = {"clinic": env["ca"].slug, "user_id": "777"}
    j = json.loads(client.get(f"/api/bot/notes/{note.pk}.json", q, **H).content)
    assert j["patient"]["passport"] == "AB1234567" and j["patient"]["pinfl"] == PINFL
    # Klinika rozi emas (sukut) -> audio saqlanmagan
    assert data["audio_saved"] is False and j["audio_saved"] is False
    assert not ScribeAudio.objects.exists() and not list(store.iterdir())


def test_bot_audio_saved_encrypted_and_exported(client, env, store, tmp_path_factory):  # noqa: F811
    env["ca"].store_audio = True
    env["ca"].save()
    _fake_with_ids(env)
    _linked(client, env)
    from django.core.files.uploadedfile import SimpleUploadedFile
    f = SimpleUploadedFile("voice.ogg", AUDIO, content_type="audio/ogg")
    data = client.post("/api/bot/scribe", {"clinic": env["ca"].slug, "user_id": "777", "mime": "audio/ogg",
                                           "audio": f}, **H).json()
    assert data["audio_saved"] is True
    rec = ScribeAudio.objects.get()
    assert rec.note_id == data["note_id"] and rec.doctor == env["doc"] and rec.consent and rec.size == len(AUDIO)
    on_disk = (store / rec.file_name).read_bytes()
    assert on_disk != AUDIO and AUDIO[:50] not in on_disk          # diskda shifrlangan
    assert audio_store.read_audio(rec) == AUDIO
    assert "AB 1234567" in rec.transcript_ai                       # o'qitish uchun to'liq matn (shifrlangan)
    with connection.cursor() as c:
        c.execute("SELECT transcript_ai FROM core_scribeaudio WHERE id=%s", [rec.pk])
        assert "1234567" not in c.fetchone()[0]

    out = tmp_path_factory.mktemp("train")
    call_command("export_training", out=str(out))
    rows = [json.loads(x) for x in (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1 and rows[0]["text_source"] == "ai" and "AB 1234567" in rows[0]["text"]
    assert (out / rows[0]["audio"]).read_bytes() == AUDIO

    # Yozuv o'chsa — audio yozuvi qoladi (o'qitish uchun), audio yozuvi o'chsa — fayl ham o'chadi
    rec.delete()
    assert not (store / rec.file_name).exists()


def test_panel_audio_linked_and_doctor_fix_kept(client, db, store, monkeypatch):
    from django.contrib.auth.models import User
    from django.core.files.uploadedfile import SimpleUploadedFile

    from core.models import ClinicStaff
    from core.tests.test_scribe import make
    clinic, booking = make("p")
    clinic.store_audio = True
    clinic.save()
    user = User.objects.create_user("adm_p", password="x")
    ClinicStaff.objects.create(user=user, clinic=clinic)
    client.force_login(user)
    raw = "Shifokor: JSHSHIR 3150 3800 1234 56. Bosh og'rig'i."

    class LLM:
        def scribe(self, **kw):
            return {"transcript": mask_ids_in_text(raw), "transcript_raw": raw, "complaint": "Bosh og'rig'i",
                    "patient_pinfl": PINFL, "vitals": {}, "medications": []}
    monkeypatch.setattr("panel.views._scribe_llm", lambda: LLM())
    r = client.post(f"/panel/bookings/{booking.pk}/note/process/",
                    {"audio": SimpleUploadedFile("a.ogg", AUDIO, content_type="audio/ogg")})
    body = r.json()
    assert "transcript_raw" not in body and PINFL not in body["transcript"] and body["audio_id"]
    rec = ScribeAudio.objects.get(pk=body["audio_id"])
    assert rec.note is None
    fixed = "Shifokor: JSHSHIR [raqam yashirildi]. Bosh og'rig'i kuchli."
    client.post(f"/panel/bookings/{booking.pk}/note/save/", {"complaint": "Bosh og'rig'i", "transcript": fixed,
                                                     "patient_pinfl": "3150 3800 1234 56",
                                                     "audio_id": rec.pk, "action": "draft"})
    rec.refresh_from_db()
    note = VisitNote.objects.get(booking=booking)
    assert rec.note == note and rec.transcript_fixed == fixed and note.patient_pinfl == PINFL
