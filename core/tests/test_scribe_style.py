"""AI-kotib shifokorga moslashadi (tashxis qo'ymaydi), tekshiruvlar, oylik hisobot va «DMED uchun» Excel varag'i."""
import io
import json

import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from openpyxl import load_workbook

from core.models import ClinicStaff, VisitNote
from core.services.scribe_style import checks, corrections, draft_snapshot, style_examples
from core.tests.test_scribe import NOTE, make


class StyleSpy:
    """Soxta AI: qaysi uslub (style) bilan chaqirilganini yozib boradi."""

    def __init__(self, result):
        self.result, self.styles = result, []

    def scribe(self, audio_bytes=None, mime_type="audio/wav", transcript=None, style=""):
        self.styles.append(style)
        return dict(self.result)


@pytest.fixture
def env(client, db, monkeypatch):
    ca, ba = make("a")
    doc = ba.slot.doctor
    u = User.objects.create_user("dok", password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=ca, role=ClinicStaff.DOCTOR, doctor=doc)
    client.force_login(u)
    spy = StyleSpy({**NOTE, "diagnosis": "", "icd10": "", "plan": "Ko'p suyuqlik ichish",
                    "medications": [{"name": "Paratsetamol", "dose": "", "how": "", "duration": ""}],
                    "vitals": {"bp": "300/20"}})
    monkeypatch.setattr("panel.views._scribe_llm", lambda: spy)
    return {"ca": ca, "ba": ba, "doc": doc, "spy": spy}


def final_note(doc, draft, **final):
    n = VisitNote(doctor=doc, source="telegram", ai_draft=draft_snapshot(draft), status=VisitNote.FINAL,
                  finalized_at=timezone.now(), **final)
    n.save()
    return n


def test_corrections_and_style_without_diagnosis_learning(env):
    doc = env["doc"]
    n = final_note(doc, {"complaint": "bosh ogrigi", "plan": "dori ichish", "diagnosis": "Gripp"},
                   complaint="Bosh og'rig'i, 3 kun", plan="Lizinopril 10 mg, ertalab 1 mahal",
                   diagnosis="Arterial gipertenziya II daraja", icd10="I11.9")
    assert set(corrections(n)) >= {"complaint", "plan", "diagnosis"}
    style = style_examples(doc)
    # uslub: AI yozgani -> shifokor tuzatgani (shikoyat, davolash)
    assert "Lizinopril 10 mg, ertalab 1 mahal" in style and "AI yozgan" in style
    # tashxis «AI yozgan -> shifokor» juftligi sifatida O'RGANILMAYDI (faqat yozish shakli ro'yxati)
    assert "AI yozgan «Gripp»" not in style
    assert "«Arterial gipertenziya II daraja» — I11.9" in style and "FAQAT shu suhbatda" in style


def test_prompt_forbids_diagnosing_when_style_given():
    from core.services.llm import GeminiLLM

    seen = {}

    class Client:
        class models:
            @staticmethod
            def generate_content(model, contents, config):
                seen["sys"] = config.system_instruction

                class R:
                    text = json.dumps({"transcript": "Shifokor: salom", "diagnosis": ""})
                return R()

    llm = GeminiLLM(api_key="x", model="m", client=Client())
    llm.scribe(transcript="Shifokor: salom", style="- Shikoyat: AI yozgan «a» -> shifokor yozgan «b»")
    assert "HECH QACHON TASHXIS QO'YMAYSAN" in seen["sys"] and "shifokor yozgan «b»" in seen["sys"]


def test_panel_saves_ai_draft_and_passes_style(client, env):
    url = f"/panel/bookings/{env['ba'].id}/note/process/"
    r = client.post(url, {"transcript": "Shifokor: nima bezovta qilyapti? Bemor: boshim"})
    data = r.json()
    assert r.status_code == 200 and env["spy"].styles == [""]       # hali tuzatilgan yozuv yo'q — uslubsiz
    # tekshiruvlar: bosim chegaradan tashqarida, dori dozasi yo'q
    assert any("Qon bosimi" in c for c in data["checks"]) and any("dozasi" in c for c in data["checks"])
    form = {k: v for k, v in NOTE.items()}
    form.update(action="final", source="text", complaint="Bosh og'rig'i — shifokor tuzatdi",
                ai_draft=json.dumps(data), diagnosis="")
    client.post(f"/panel/bookings/{env['ba'].id}/note/save/", form)
    note = VisitNote.objects.get(booking=env["ba"])
    assert note.ai_draft.get("complaint") == NOTE["complaint"] and "complaint" in corrections(note)
    # keyingi yozuvda AI shu shifokor uslubini oladi
    _, b2 = make("b")
    other = VisitNote.objects.create(doctor=env["doc"], source="telegram", complaint="x")
    client.post(f"/panel/notes/{other.pk}/process/", {"transcript": "Shifokor: qanday? Bemor: yaxshi emas"})
    assert "Bosh og'rig'i — shifokor tuzatdi" in env["spy"].styles[-1]


def test_checks_rules():
    assert checks({"vitals": {"bp": "120/80", "pulse": "72", "temp": "36.6"}, "medications": []}) == []
    out = checks({"vitals": {"bp": "80/120", "pulse": "400"}, "diagnosis": "Gripp", "icd10": "",
                  "medications": [{"name": "Amoksitsillin", "dose": ""}], "plan": "Ambroksol [?]"})
    joined = " ".join(out)
    assert "Qon bosimi" in joined and "Puls" in joined and "MKB-10" in joined and "dozasi" in joined and "[?]" in joined


def test_monthly_report_and_dmed_sheet(client, env):
    doc = env["doc"]
    final_note(doc, {"complaint": "a"}, complaint="Bosh og'rig'i", diagnosis="Arterial gipertenziya", icd10="I10",
               patient_full_name="Karimova Dilnoza", medications=[{"name": "Lizinopril", "dose": "10 mg"}])
    page = client.get("/panel/hisobot/").content.decode()
    assert "Oylik hisobot" in page and "I10" in page and "Lizinopril" in page
    r = client.get("/panel/hisobot/?excel=1")
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames[0] == "Oylik hisobot" and "DMED uchun" in wb.sheetnames
    rows = list(wb["DMED uchun"].iter_rows(values_only=True))
    assert rows[0][1] == "Bemor F.I.Sh." and any("Karimova Dilnoza" in str(c) for row in rows[1:] for c in row)
    # boshqa shifokorning yozuvi hisobotga tushmaydi
    _, b2 = make("c")
    VisitNote.objects.create(doctor=b2.slot.doctor, source="telegram", complaint="Begona", diagnosis="Begona tashxis")
    assert "Begona tashxis" not in client.get("/panel/hisobot/").content.decode()


def test_bot_summary_shows_checks(client, env, settings, monkeypatch):
    from core.models import DoctorBotKey
    from core.tests.test_bot_doctor import H, SECRET, link, send_audio

    settings.BOT_SHARED_SECRET = SECRET

    class Svc:
        llm = env["spy"]
    monkeypatch.setattr("core.bot_api.get_service", lambda: Svc)
    assert link(client, env["ca"], "555", DoctorBotKey.issue(env["doc"]).code)["ok"]
    r = send_audio(client, env["ca"], "555")
    assert r.status_code == 200 and "Tekshiring" in r.json()["summary"]
    assert VisitNote.objects.get(pk=r.json()["note_id"]).ai_draft.get("plan") == "Ko'p suyuqlik ichish"
