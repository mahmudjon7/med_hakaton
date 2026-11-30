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

    def scribe(self, audio_bytes=None, mime_type="audio/wav", transcript=None, style=""):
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


def test_uploaded_audio_file_formats(client, env):
    """Tayyor fayl yuklash: Telegram ovozi (.oga, octet-stream), mp3, m4a — MIME Gemini turiga keltiriladi."""
    ba, fake = env["ba"], env["fake"]
    url = f"/panel/bookings/{ba.id}/note/process/"
    cases = [("voice.oga", "application/octet-stream", "audio/ogg"),
             ("qabul.mp3", "audio/mpeg", "audio/mp3"),
             ("rec.m4a", "audio/x-m4a", "audio/mp4"),
             ("a.opus", "audio/opus", "audio/ogg")]
    for name, ctype, expected in cases:
        f = SimpleUploadedFile(name, b"\x00" * 3000, content_type=ctype)
        r = client.post(url, {"audio": f})
        assert r.status_code == 200, name
        assert fake.calls[-1] == ("audio", expected), name
    bad = SimpleUploadedFile("hujjat.pdf", b"%PDF" * 100, content_type="application/octet-stream")
    assert client.post(url, {"audio": bad}).status_code == 400
    big = SimpleUploadedFile("katta.mp3", b"\x00" * (15 * 1024 * 1024 + 1), content_type="audio/mpeg")
    assert client.post(url, {"audio": big}).status_code == 400


def test_patient_info_saved_and_exported(client, env):
    import io
    from openpyxl import load_workbook

    ba = env["ba"]
    page = client.get(f"/panel/bookings/{ba.id}/note/").content.decode()
    assert "Audio faylni yuklash" in page and "Bemor F.I.Sh." in page
    save(client, ba, "final", patient_full_name="Karimov Alisher Bahodirovich", patient_birth="12.03.1980",
         patient_gender="erkak", patient_address="Toshkent, Chilonzor 5")
    note = VisitNote.objects.get()
    assert note.patient_full_name == "Karimov Alisher Bahodirovich" and note.patient_birth == "12.03.1980"
    pr = client.get(f"/panel/notes/{note.id}/print/").content.decode()
    assert "Karimov Alisher Bahodirovich" in pr and "Chilonzor 5" in pr and "12.03.1980" in pr
    data = json.loads(client.get(f"/panel/notes/{note.id}.json").content)
    assert data["patient"]["name"] == "Karimov Alisher Bahodirovich" and data["patient"]["booking_name"] == "Bemor a"
    assert data["patient"]["gender"] == "erkak"
    ws = load_workbook(io.BytesIO(client.get("/panel/notes/export.xlsx").content)).active
    rows = list(ws.iter_rows(values_only=True))
    assert "Manzil" in rows[0] and "Karimov Alisher Bahodirovich" in rows[1] and "Toshkent, Chilonzor 5" in rows[1]


def test_patient_name_falls_back_to_booking(client, env):
    ba = env["ba"]
    save(client, ba, "final")  # AI ism topmadi
    note = VisitNote.objects.get()
    assert note.patient_full_name == ""
    assert json.loads(client.get(f"/panel/notes/{note.id}.json").content)["patient"]["name"] == "Bemor a"
    assert "Bemor a" in client.get(f"/panel/notes/{note.id}/print/").content.decode()


def test_gemini_scribe_returns_patient_fields():
    resp = text(json.dumps({**NOTE, "patient_full_name": "Karimova Dilnoza", "patient_birth": "34 yosh",
                            "patient_gender": "ayol", "patient_address": ""}))
    llm = GeminiLLM(model="m", clients=[FakeClient([resp])], fallback_models=[])
    out = llm.scribe(audio_bytes=b"x", mime_type="audio/ogg")
    assert out["patient_full_name"] == "Karimova Dilnoza" and out["patient_birth"] == "34 yosh"
    assert out["patient_address"] == "" and out["diagnosis"] == "Arterial gipertenziya"


# --- Tuzilgan qism: ko'rsatkichlar, dorilar, tahlillar, allergiya, MKB-10 ---

STRUCT = {"vitals": {"bp": "160/100 mm sim.ust.", "pulse": "88 /daq", "temp": "", "spo2": "", "resp": "",
                     "weight": "", "height": ""},
          "medications": [{"name": "Lizinopril", "dose": "10 mg", "how": "kuniga 1 mahal, ertalab", "duration": "doimiy"},
                          {"name": "Aspirin", "dose": "75 mg", "how": "kechqurun", "duration": "1 oy"}],
          "tests_ordered": ["Umumiy qon tahlili", "EKG"], "allergies": "penitsillin", "icd10": "i10"}


def test_clean_structured_validates():
    from core.services.llm import clean_structured
    out = clean_structured({**STRUCT, "medications": STRUCT["medications"] + [{"name": ""}, "noto'g'ri"],
                            "vitals": {"bp": "120/80", "foo": "x"}})
    assert out["icd10"] == "I10" and len(out["medications"]) == 2
    assert out["vitals"]["bp"] == "120/80" and "foo" not in out["vitals"] and out["vitals"]["pulse"] == ""
    assert out["tests_ordered"] == "- Umumiy qon tahlili\n- EKG"
    assert clean_structured({"icd10": "gipertenziya"})["icd10"] == ""      # kod formati emas — tashlanadi
    assert clean_structured({"icd10": "J20.9"})["icd10"] == "J20.9"


def test_gemini_scribe_returns_structured():
    resp = text(json.dumps({**NOTE, **STRUCT, "patient_full_name": "", "patient_birth": "", "patient_gender": "",
                            "patient_address": ""}))
    out = GeminiLLM(model="m", clients=[FakeClient([resp])], fallback_models=[]).scribe(transcript="x" * 30)
    assert out["vitals"]["bp"] == "160/100 mm sim.ust." and out["medications"][1]["name"] == "Aspirin"
    assert out["icd10"] == "I10" and out["allergies"] == "penitsillin"


def save_structured(client, booking, action="final"):
    data = {k: v for k, v in NOTE.items()}
    data.update(action=action, source="audio", v_bp="160/100", v_pulse="88", v_temp="36.6",
                med_name=["Lizinopril", "Aspirin", ""], med_dose=["10 mg", "75 mg", ""],
                med_how=["ertalab", "kechqurun", ""], med_duration=["doimiy", "1 oy", ""],
                tests_ordered="- UQT\n- EKG", allergies="penitsillin", icd10="i10")
    return client.post(f"/panel/bookings/{booking.id}/note/save/", data)


def test_structured_saved_printed_and_exported(client, env):
    import io
    from openpyxl import load_workbook

    ba = env["ba"]
    save_structured(client, ba)
    n = VisitNote.objects.get()
    assert n.vitals["bp"] == "160/100" and n.vitals["spo2"] == "" and n.icd10 == "I10"
    assert [m["name"] for m in n.medications] == ["Lizinopril", "Aspirin"]   # bo'sh qator tashlandi
    page = client.get(f"/panel/bookings/{ba.id}/note/").content.decode()
    assert 'value="Lizinopril"' in page and 'value="160/100"' in page
    pr = client.get(f"/panel/notes/{n.id}/print/").content.decode()
    assert "MKB-10: I10" in pr and "Lizinopril" in pr and "160/100" in pr and "penitsillin" in pr
    data = json.loads(client.get(f"/panel/notes/{n.id}.json").content)
    assert data["vitals"]["bp"] == "160/100" and data["medications"][0] == {
        "name": "Lizinopril", "dose": "10 mg", "how": "ertalab", "duration": "doimiy"}
    assert data["tests_ordered"] == ["UQT", "EKG"] and data["icd10"] == "I10"
    wb = load_workbook(io.BytesIO(client.get("/panel/notes/export.xlsx").content))
    ws, wm = wb["Yozuvlar"], wb["Dorilar"]
    head, row = [c.value for c in ws[1]], [c.value for c in ws[2]]
    assert row[head.index("Qon bosimi")] == "160/100" and row[head.index("Puls")] == "88"
    assert row[head.index("MKB-10")] == "I10" and "1) Lizinopril — 10 mg" in row[head.index("Dorilar")]
    meds = list(wm.iter_rows(min_row=2, values_only=True))
    assert len(meds) == 2 and meds[1][5] == "Aspirin" and meds[1][-2] == "I10"
