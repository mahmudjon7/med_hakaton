"""Shifokor rejimi (bot): paneldan kalit -> botga yuborish -> audio -> AI-kotib yozuvi -> Excel/JSON."""
import datetime as dt
import io
import json

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.models import ClinicStaff, Doctor, DoctorBotKey, VisitNote
from core.tests.test_scribe import NOTE, STRUCT, make

SECRET = "test-bot-secret"
H = {"HTTP_X_BOT_SECRET": SECRET}


class FakeScribeLLM:
    def __init__(self):
        self.calls = []

    def scribe(self, audio_bytes=None, mime_type="audio/wav", transcript=None, style=""):
        self.calls.append(mime_type)
        return {**NOTE, **STRUCT, "icd10": "I10", "tests_ordered": "- UQT\n- EKG",
                "patient_full_name": "Karimova Dilnoza", "patient_birth": "52 yosh", "patient_gender": "ayol",
                "patient_address": ""}


@pytest.fixture
def env(client, db, settings, monkeypatch):
    settings.BOT_SHARED_SECRET = SECRET
    ca, ba = make("a")
    cb, bb = make("b")
    fake = FakeScribeLLM()

    class Svc:
        llm = fake
    monkeypatch.setattr("core.bot_api.get_service", lambda: Svc)
    return {"ca": ca, "cb": cb, "doc": ba.slot.doctor, "other": bb.slot.doctor, "fake": fake}


def link(client, clinic, user_id, code):
    return client.post("/api/bot/link", json.dumps({"clinic": clinic.slug, "user_id": user_id, "code": code}),
                       content_type="application/json", **H).json()


def send_audio(client, clinic, user_id, mime="audio/ogg"):
    f = SimpleUploadedFile("voice.ogg", b"\x00" * 4000, content_type="application/octet-stream")
    return client.post("/api/bot/scribe", {"clinic": clinic.slug, "user_id": user_id, "mime": mime, "audio": f}, **H)


def test_full_flow_key_audio_files(client, env):
    key = DoctorBotKey.issue(env["doc"])
    assert key.code.startswith("QA-") and key.valid
    r = link(client, env["ca"], "777", key.code.lower())          # katta-kichik harf farqi yo'q
    assert r["ok"] and r["doctor"] == env["doc"].full_name
    env["doc"].refresh_from_db()
    assert env["doc"].telegram_user_id == "777"
    assert not link(client, env["ca"], "888", key.code)["ok"]       # bir martalik

    r = send_audio(client, env["ca"], "777")
    assert r.status_code == 200 and env["fake"].calls == ["audio/ogg"]
    data = r.json()
    note = VisitNote.objects.get(pk=data["note_id"])
    assert note.booking is None and note.doctor == env["doc"] and note.source == "telegram" and note.status == "draft"
    assert note.icd10 == "I10" and note.medications[0]["name"] == "Lizinopril"
    s = data["summary"]
    assert "Karimova Dilnoza" in s and "Lizinopril" in s and "MKB-10: I10" in s and "Qon bosimi" in s

    q = {"clinic": env["ca"].slug, "user_id": "777"}
    x = client.get(f"/api/bot/notes/{note.pk}.xlsx", q, **H)
    assert x.status_code == 200 and "spreadsheetml" in x["Content-Type"]
    from openpyxl import load_workbook
    rows = list(load_workbook(io.BytesIO(x.content))["Yozuvlar"].iter_rows(values_only=True))
    assert len(rows) == 2 and "Karimova Dilnoza" in rows[1] and "bot" in rows[1]
    j = json.loads(client.get(f"/api/bot/notes/{note.pk}.json", q, **H).content)
    assert j["booking_id"] is None and j["icd10"] == "I10" and j["doctor"] == env["doc"].full_name


def test_patient_audio_is_not_scribed(client, env):
    r = send_audio(client, env["ca"], "12345")                      # ulanmagan — bemor
    assert r.status_code == 403 and r.json()["error"] == "not_doctor" and not env["fake"].calls


def test_key_from_other_clinic_and_expired(client, env):
    k_other = DoctorBotKey.issue(env["other"])
    assert not link(client, env["ca"], "777", k_other.code)["ok"]  # boshqa klinika botiga yaroqsiz
    k = DoctorBotKey.issue(env["doc"])
    DoctorBotKey.objects.filter(pk=k.pk).update(expires_at=timezone.now() - dt.timedelta(minutes=1))
    assert not link(client, env["ca"], "777", k.code)["ok"]


def test_cannot_fetch_others_notes_and_secret_required(client, env):
    note = VisitNote.objects.create(doctor=env["other"], complaint="Maxfiy")
    k = DoctorBotKey.issue(env["doc"])
    link(client, env["ca"], "777", k.code)
    assert client.get(f"/api/bot/notes/{note.pk}.json", {"clinic": env["ca"].slug, "user_id": "777"}, **H).status_code == 404
    assert client.get(f"/api/bot/notes/{note.pk}.json", {"clinic": env["cb"].slug, "user_id": "777"}).status_code == 403
    assert client.post("/api/bot/link", "{}", content_type="application/json").status_code == 403


def test_unlink_and_new_key_replaces_old(client, env):
    k1 = DoctorBotKey.issue(env["doc"])
    k2 = DoctorBotKey.issue(env["doc"])                             # eskisi bekor bo'ladi
    assert not DoctorBotKey.objects.filter(pk=k1.pk).exists() and k2.valid
    link(client, env["ca"], "777", k2.code)
    r = client.post("/api/bot/unlink", json.dumps({"clinic": env["ca"].slug, "user_id": "777"}),
                    content_type="application/json", **H).json()
    assert r["ok"] and Doctor.objects.get(pk=env["doc"].pk).telegram_user_id == ""


def test_panel_key_and_bot_note_page(client, env):
    """Shifokor panelda kalit oladi; botdan kelgan yozuv panelda ochiladi, tahrirlanadi va tasdiqlanadi."""
    env["ca"].telegram_bot_username = "klinika_a_bot"
    env["ca"].save()
    u = User.objects.create_user("dok_bot", password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=env["ca"], role=ClinicStaff.DOCTOR, doctor=env["doc"])
    client.force_login(u)
    client.post(f"/panel/doctors/{env['doc'].pk}/bot-key/")
    page = client.get(f"/panel/doctors/{env['doc'].pk}/edit/").content.decode()
    code = DoctorBotKey.objects.get(doctor=env["doc"]).code
    assert code in page and "@klinika_a_bot" in page
    assert code not in client.get(f"/panel/doctors/{env['doc'].pk}/edit/").content.decode()   # bir marta

    note = VisitNote.objects.create(doctor=env["doc"], source="telegram", complaint="Bosh og'rig'i")
    lst = client.get("/panel/notes/").content.decode()
    assert f"/panel/notes/{note.pk}/" in lst and "bot" in lst
    page = client.get(f"/panel/notes/{note.pk}/").content.decode()
    assert "Telegram bot orqali" in page and "Bosh og&#x27;rig&#x27;i" in page
    data = {k: v for k, v in NOTE.items()}
    data.update(action="final", source="telegram")
    client.post(f"/panel/notes/{note.pk}/save/", data)
    note.refresh_from_db()
    assert note.status == "final" and note.diagnosis == NOTE["diagnosis"]
    assert client.get(f"/panel/notes/{note.pk}/print/").status_code == 200


def test_other_doctor_cannot_open_bot_note(client, env):
    note = VisitNote.objects.create(doctor=env["doc"], complaint="x")
    other = Doctor.objects.create(full_name="Dr. Boshqa", specialty=env["doc"].specialty)
    u = User.objects.create_user("dok2", password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=env["ca"], role=ClinicStaff.DOCTOR, doctor=other)
    client.force_login(u)
    assert client.get(f"/panel/notes/{note.pk}/").status_code == 404


def test_bot_save_button_and_notes_page_key(client, env):
    """Botdagi «✅ Bazaga saqlash» faqat o'z yozuvini tasdiqlaydi; shifokorning «Yozuvlar» sahifasida kalit va bot havolasi."""
    key = DoctorBotKey.issue(env["doc"])
    assert link(client, env["ca"], "777", key.code)["ok"]
    r = send_audio(client, env["ca"], "777")
    note_id = r.json()["note_id"]
    assert "Bazaga saqlash" in r.json()["summary"]
    save = lambda uid, nid=note_id, **h: client.post(f"/api/bot/notes/{nid}/save",
                                                     json.dumps({"clinic": env["ca"].slug, "user_id": uid}),
                                                     content_type="application/json", **h)
    assert save("777").status_code == 403                                # maxfiy kalitsiz
    assert save("999", **H).status_code == 404                           # boshqa odam
    other = VisitNote.objects.create(doctor=env["other"], source="telegram", complaint="x")
    assert save("777", nid=other.pk, **H).status_code == 404             # boshqa shifokorning yozuvi
    r = save("777", **H)
    assert r.status_code == 200 and r.json()["ok"]
    note = VisitNote.objects.get(pk=note_id)
    assert note.status == "final" and note.finalized_at is not None

    # panel: shifokor «Yozuvlar» da kalit oladi, «Botni ochish va ulash» havolasi kalit bilan
    env["cb"].telegram_bot_username = "klinika_b_bot"
    env["cb"].save()
    u = User.objects.create_user("dok_notes", password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=env["cb"], role=ClinicStaff.DOCTOR, doctor=env["other"])
    client.force_login(u)
    r = client.post(f"/panel/doctors/{env['other'].pk}/bot-key/")
    assert r.status_code == 302 and r.url.endswith("/panel/notes/#bot")
    page = client.get("/panel/notes/").content.decode()
    code = DoctorBotKey.objects.filter(doctor=env["other"]).latest("id").code
    assert f"https://t.me/klinika_b_bot?start={code}" in page and "Botni ochish va ulash" in page
