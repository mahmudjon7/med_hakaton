"""AI-kotib: qabul suhbatidan tibbiy yozuv (Gemini mock qilingan)."""
import datetime as dt
import json

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.models import Booking, Clinic, ClinicStaff, Doctor, Specialty, VisitNote
from core.services import scheduling
from core.services.llm import GeminiLLM, LLMError
from core.tests.test_chat import FakeClient, text

NOTE = {"transcript": "Shifokor: Nima bezovta qilyapti?\nBemor: Boshim og'riyapti.",
        "complaint": "- Bosh og'rig'i", "history": "- 3 kun", "examination": "- Qon bosimi: 160/100",
        "diagnosis": "Arterial gipertenziya", "plan": "- Lizinopril 10 mg", "next_visit": "1 haftadan keyin"}


class FakeScribe:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result or dict(NOTE), error, []

    def scribe(self, audio_bytes=None, mime_type="audio/wav", transcript=None):
        self.calls.append(("audio" if audio_bytes is not None else "text", mime_type if audio_bytes else transcript))
        if self.error:
            raise self.error
        return dict(self.result)


def make(slug):
    c = Clinic.objects.create(name=f"Klinika {slug}", slug=slug)
    sp = Specialty.objects.create(clinic=c, name="Terapevt")
    d = Doctor.objects.create(full_name=f"Dr. {slug}", specialty=sp, work_days="0,1,2,3,4,5,6")
    scheduling.generate_slots(d, timezone.localdate(), 3)
    day = timezone.localdate() + dt.timedelta(days=1)
    slot = d.slots.filter(date=day, status="free").order_by("start_time").first()
    r = scheduling.book_slot(slot.id, f"Bemor {slug}", "+998901234567")
    return c, Booking.objects.get(id=r["booking_id"])


@pytest.fixture
def env(client, db, monkeypatch):
    ca, ba = make("a")
    cb, bb = make("b")
    u = User.objects.create_user("shifokor_a", password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=ca)
    client.force_login(u)
    fake = FakeScribe()
    monkeypatch.setattr("panel.views._scribe_llm", lambda: fake)
    return {"ba": ba, "bb": bb, "fake": fake}


def save(client, booking, action="draft", **over):
    data = {k: v for k, v in NOTE.items()}
    data.update(over, action=action, source="text")
    return client.post(f"/panel/bookings/{booking.id}/note/save/", data)


def test_page_and_text_processing(client, env):
    ba = env["ba"]
    page = client.get(f"/panel/bookings/{ba.id}/note/").content.decode()
    assert "AI-kotib: Bemor a" in page and "Matndan yozuv tuzish" in page
    r = client.post(f"/panel/bookings/{ba.id}/note/process/", {"transcript": "Shifokor: ... Bemor: boshim og'riyapti"})
    assert r.status_code == 200 and r.json()["diagnosis"] == "Arterial gipertenziya" and r.json()["source"] == "text"
    assert not VisitNote.objects.exists()  # process saqlamaydi — shifokor tekshirib saqlaydi


def test_audio_processing_and_validation(client, env):
    ba, fake = env["ba"], env["fake"]
    url = f"/panel/bookings/{ba.id}/note/process/"
    wav = SimpleUploadedFile("q.wav", b"RIFF" + b"\x00" * 100, content_type="audio/wav")
    r = client.post(url, {"audio": wav})
    assert r.status_code == 200 and r.json()["source"] == "audio" and fake.calls[-1] == ("audio", "audio/wav")
    bad = SimpleUploadedFile("q.mp4", b"x" * 10, content_type="video/mp4")
    assert client.post(url, {"audio": bad}).status_code == 400
    assert client.post(url, {}).status_code == 400


def test_llm_error_and_no_speech(client, env, monkeypatch):
    ba = env["ba"]
    url = f"/panel/bookings/{ba.id}/note/process/"
    monkeypatch.setattr("panel.views._scribe_llm", lambda: FakeScribe(error=LLMError("429")))
    assert client.post(url, {"transcript": "x" * 30}).status_code == 503
    monkeypatch.setattr("panel.views._scribe_llm", lambda: FakeScribe(result={**NOTE, "transcript": ""}))
    wav = SimpleUploadedFile("q.wav", b"RIFF" + b"\x00" * 100, content_type="audio/wav")
    assert client.post(url, {"audio": wav}).status_code == 422


def test_save_draft_then_final_and_lock(client, env):
    ba = env["ba"]
    save(client, ba, "draft")
    note = VisitNote.objects.get(booking=ba)
    assert note.status == "draft" and note.plan == "- Lizinopril 10 mg" and note.created_by.username == "shifokor_a"
    save(client, ba, "final", plan="- Lizinopril 10 mg, ertalab")
    note.refresh_from_db()
    assert note.status == "final" and note.finalized_at and note.plan.endswith("ertalab")
    save(client, ba, "draft", plan="O'ZGARTIRILDI")
    note.refresh_from_db()
    assert note.plan.endswith("ertalab")  # tasdiqlangan yozuv o'zgarmaydi
    assert client.post(f"/panel/bookings/{ba.id}/note/process/", {"transcript": "x" * 30}).status_code == 409


def test_empty_note_not_saved(client, env):
    ba = env["ba"]
    save(client, ba, "draft", **{k: "" for k, _ in VisitNote.FIELDS})
    assert not VisitNote.objects.exists()


def test_print_json_and_list(client, env):
    ba = env["ba"]
    save(client, ba, "final")
    note = VisitNote.objects.get()
    page = client.get(f"/panel/notes/{note.id}/print/").content.decode()
    assert "Lizinopril 10 mg" in page and "Bemor a" in page and "QORALAMA" not in page
    r = client.get(f"/panel/notes/{note.id}.json")
    data = json.loads(r.content)
    assert data["note"]["diagnosis"] == "Arterial gipertenziya" and data["patient"]["name"] == "Bemor a"
    assert "attachment" in r["Content-Disposition"]
    assert "Bemor a" in client.get("/panel/notes/").content.decode()


def test_notes_excel_export(client, env):
    import io
    from openpyxl import load_workbook

    ba, bb = env["ba"], env["bb"]
    save(client, ba, "final")
    VisitNote.objects.create(booking=bb, complaint="Maxfiy shikoyat")  # boshqa klinika
    r = client.get("/panel/notes/export.xlsx")
    assert r.status_code == 200 and ".xlsx" in r["Content-Disposition"]
    ws = load_workbook(io.BytesIO(r.content)).active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][0] == "Yozuv ID" and len(rows) == 2
    flat = " ".join(str(v) for v in rows[1])
    assert "Bemor a" in flat and "Arterial gipertenziya" in flat and "tasdiqlangan" in flat
    assert "Maxfiy shikoyat" not in " ".join(str(v) for row in rows for v in row)
    d = ba.slot.date
    far = d.replace(year=d.year + 1).isoformat()
    ws = load_workbook(io.BytesIO(client.get(f"/panel/notes/export.xlsx?from={far}&to={far}").content)).active
    assert ws.max_row == 1  # faqat sarlavha


def test_other_clinic_is_isolated(client, env):
    bb = env["bb"]
    other = VisitNote.objects.create(booking=bb, complaint="Maxfiy shikoyat")
    for url in [f"/panel/bookings/{bb.id}/note/", f"/panel/notes/{other.id}/print/", f"/panel/notes/{other.id}.json"]:
        assert client.get(url).status_code == 404, url
    assert client.post(f"/panel/bookings/{bb.id}/note/process/", {"transcript": "x" * 30}).status_code == 404
    assert client.post(f"/panel/bookings/{bb.id}/note/save/", {"complaint": "x", "action": "draft"}).status_code == 404
    assert "Maxfiy shikoyat" not in client.get("/panel/notes/").content.decode()
    assert env["fake"].calls == []


def test_dashboard_shows_scribe_button(client, env):
    ba = env["ba"]
    page = client.get(f"/panel/?date={ba.slot.date}").content.decode()
    assert f"/panel/bookings/{ba.id}/note/" in page and "AI-kotib" in page


def test_gemini_scribe_parses_json_and_keeps_text():
    payload = json.dumps({**NOTE, "transcript": "AI qayta yozgan matn"})
    llm = GeminiLLM(model="m", client=FakeClient([text(payload)]), sleep=lambda s: None, fallback_models=[])
    r = llm.scribe(transcript="Asl matn")
    assert r["diagnosis"] == "Arterial gipertenziya" and r["transcript"] == "Asl matn"
    bad = GeminiLLM(model="m", client=FakeClient([text("bu json emas")]), sleep=lambda s: None, fallback_models=[])
    with pytest.raises(LLMError):
        bad.scribe(transcript="x")
    with pytest.raises(LLMError):
        bad.scribe()
