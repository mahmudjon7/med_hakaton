"""Kengaytma kaliti (panel), AI kunlik hisobot, provayder almashuvi va 103 mobil ilova."""
import io
import json
import math
import wave
from array import array

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

from core.models import Clinic, ClinicStaff, EmergencyCall, ExtensionKey, VisitNote
from core.services import daily_report
from core.services.llm import LLMError
from core.tests.test_bot_doctor import env  # noqa: F401  (fixture)


class Writer:
    def __init__(self, text="Bugun hammasi joyida.", fail=False):
        self.text, self.fail, self.prompts = text, fail, []

    def write(self, system, prompt, temperature=0.4):
        self.prompts.append(prompt)
        if self.fail:
            raise LLMError("x")
        return self.text


def _doctor_login(client, doctor, username="dr_x"):
    user = get_user_model().objects.create_user(username, password="Parol-12345")
    ClinicStaff.objects.create(user=user, clinic=doctor.specialty.clinic, role=ClinicStaff.DOCTOR, doctor=doctor)
    client.force_login(user)
    return user


def _wav(seconds=1):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(array("h", (int(9000 * math.sin(i / 8)) for i in range(16000 * seconds))).tobytes())
    return buf.getvalue()


def test_panel_extension_key_for_doctor_without_account(client, env):  # noqa: F811
    admin = get_user_model().objects.create_user("adm", password="Parol-12345")
    ClinicStaff.objects.create(user=admin, clinic=env["ca"], role=ClinicStaff.ADMIN)
    client.force_login(admin)
    doc = env["doc"]
    assert not ClinicStaff.objects.filter(doctor=doc).exists()
    assert client.get("/panel/kengaytma/").status_code == 200
    r = client.post(f"/panel/kengaytma/{doc.pk}/kalit/")
    assert r.status_code == 302
    key = ExtensionKey.objects.get(doctor=doc)
    staff = ClinicStaff.objects.get(doctor=doc)              # akkaunt o'zi ochildi (parolsiz)
    assert not staff.user.has_usable_password()
    page = client.get("/panel/kengaytma/").content.decode()
    assert key.code in page
    assert key.code not in client.get("/panel/kengaytma/").content.decode()   # bir marta ko'rsatiladi
    # boshqa klinika shifokoriga kalit berib bo'lmaydi
    assert client.post(f"/panel/kengaytma/{env['other'].pk}/kalit/").status_code == 404
    # kengaytma shu kalit bilan kiradi
    r = client.post("/api/desktop/login", json.dumps({"key": key.code}), content_type="application/json")
    assert r.status_code == 200 and r.json()["doctor"] == doc.full_name


def test_extension_zip_has_server_url(client, env, settings):  # noqa: F811
    import zipfile
    settings.BACKEND_URL = ""                       # markaziy manzil berilmagan: panel ochilgan manzil
    _doctor_login(client, env["doc"])
    r = client.get("/panel/kengaytma/qabul-ai-kengaytma.zip")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    js = z.read("qabul-ai-kengaytma/panel.js").decode()
    assert 'const DEFAULT_SERVER = "http://testserver";' in js
    assert "qabul-ai-kengaytma/manifest.json" in z.namelist()


def test_daily_report_facts_and_fallback(client, env, monkeypatch):  # noqa: F811
    doc = env["doc"]
    VisitNote.objects.create(doctor=doc, source="desktop", diagnosis="Gipertoniya", status=VisitNote.FINAL)
    VisitNote.objects.create(doctor=doc, source="telegram")
    facts = daily_report.doctor_facts(doc)
    assert facts["ai_kotib_yozuvlari"] == 2 and facts["tasdiqlangan"] == 1 and facts["tasdiqlanmagan_qoralama"] == 1
    assert facts["eng_kop_tashxislar"][0]["tashxis"] == "Gipertoniya"
    w = Writer()
    assert daily_report.summarize(facts, writer=w) == ("Bugun hammasi joyida.", True)
    assert "Gipertoniya" in w.prompts[0]
    text, ok = daily_report.summarize({**facts, "kun": "boshqa"}, writer=Writer(fail=True))
    assert not ok and "AI-kotib yozuvlari: 2 ta" in text and "qoralama" in text

    from django.core.cache import cache
    cache.clear()                                                       # bir xil faktlar keshda turadi
    monkeypatch.setattr("core.services.text_ai.get_writer", lambda: Writer("Panel hisoboti."))
    _doctor_login(client, doc)
    page = client.get("/panel/kunlik/").content.decode()
    assert "Panel hisoboti." in page and "Ovoz chiqarib" in page
    r = client.post("/panel/kunlik/savol/", {"q": "nechta qoralama?"})
    assert r.json()["answer"] == "Panel hisoboti."


def test_local_provider(monkeypatch):
    from core.services import text_ai
    monkeypatch.setenv("AI_PROVIDER", "local")
    seen = {}

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def opener(req, timeout):
        seen["url"], seen["body"] = req.full_url, json.loads(req.data)
        return Resp(json.dumps({"choices": [{"message": {"content": " Salom "}}]}).encode())
    llm = text_ai.LocalLLM(url="http://127.0.0.1:8080/v1/", model="qwen", key="", opener=opener)
    assert llm.write("sys", "faktlar") == "Salom"
    assert seen["url"] == "http://127.0.0.1:8080/v1/chat/completions" and seen["body"]["model"] == "qwen"
    assert text_ai.provider_label() == "o'z modelimiz"

    def broken(req, timeout):
        raise OSError("refused")
    try:
        text_ai.LocalLLM(url="http://x/v1", model="m", key="", opener=broken).write("s", "p")
        assert False
    except LLMError:
        pass


def test_ambulance_flow(client, env, monkeypatch):  # noqa: F811
    clinic = env["ca"]
    clinic.kind = Clinic.AMBULANCE
    clinic.save()
    doc = env["doc"]
    monkeypatch.setattr("ambulance.views.get_service", lambda: type("S", (), {"llm": env["fake"]}))
    # oddiy klinika xodimi 103 ga kira olmaydi
    other = get_user_model().objects.create_user("oddiy", password="Parol-12345")
    ClinicStaff.objects.create(user=other, clinic=env["cb"], role=ClinicStaff.DOCTOR, doctor=env["other"])
    r = client.post("/103/kirish/", {"username": "oddiy", "password": "Parol-12345"})
    assert "biriktirilmagan" in r.content.decode()

    _doctor_login(client, doc, "brigada1")
    client.logout()
    assert client.get("/103/").status_code == 302
    key = ExtensionKey.issue(doc)
    r = client.post("/103/kirish/", {"key": key.code.lower()})
    assert r.status_code == 302 and r["Location"] == "/103/"
    assert client.get("/103/").status_code == 200

    r = client.post("/103/yangi/", {"address": "Chilonzor 5-12", "reason": "", "priority": "urgent"})
    call = EmergencyCall.objects.get()
    assert r["Location"] == f"/103/{call.pk}/"
    r = client.post(f"/103/{call.pk}/audio/", {"audio": SimpleUploadedFile("a.wav", _wav(), content_type="audio/wav")})
    assert r.status_code == 200, r.content
    call.refresh_from_db()
    assert call.note.source == "103" and call.note.status == VisitNote.DRAFT and call.reason   # sabab shikoyatdan
    page = client.get(f"/103/{call.pk}/").content.decode()
    assert "Karimova Dilnoza" in page

    r = client.post(f"/103/{call.pk}/", {"action": "close", "outcome": "hospital", "hospital": ""})
    assert "Qaysi shifoxonaga" in r.content.decode()
    r = client.post(f"/103/{call.pk}/", {"action": "close", "outcome": "hospital", "hospital": "1-shifoxona",
                                         "complaint": "Ko'krakda og'riq", "bp": "160/100"})
    assert r.status_code == 302
    call.refresh_from_db()
    assert call.closed and call.note.status == VisitNote.FINAL and call.note.vitals["bp"] == "160/100"
    assert call.note.complaint == "Ko'krakda og'riq"

    facts = daily_report.doctor_facts(doc)
    assert facts["chaqiruvlar"] == 1 and facts["shifoxonaga_olib_ketilgan"] == 1
    monkeypatch.setattr("core.services.text_ai.get_writer", lambda: Writer("103 hisobot."))
    assert "103 hisobot." in client.get("/103/hisobot/").content.decode()
    assert client.get("/103/manifest.webmanifest").json()["start_url"] == "/103/"


def test_phone_qr_login_and_install(client, env):  # noqa: F811
    admin = get_user_model().objects.create_user("adm2", password="Parol-12345")
    ClinicStaff.objects.create(user=admin, clinic=env["ca"], role=ClinicStaff.ADMIN)
    client.force_login(admin)
    doc = env["doc"]
    assert client.get("/panel/telefon/").status_code == 200
    client.post(f"/panel/telefon/{doc.pk}/qr/")
    key = ExtensionKey.objects.get(doctor=doc, purpose=ExtensionKey.MOBILE)
    page = client.get("/panel/telefon/").content.decode()
    assert "<svg" in page and f"/m/{key.code}/" in page
    # QR kalit kengaytmaga yaramaydi (faqat telefon uchun)
    r = client.post("/api/desktop/login", json.dumps({"key": key.code}), content_type="application/json")
    assert r.status_code == 401
    phone = type(client)()
    r = phone.get(f"/m/{key.code}/")
    assert r.status_code == 302 and r["Location"] == "/m/"
    page = phone.get("/m/").content.decode()
    assert "Ilovani o'rnatish" in page and "/panel/manifest.webmanifest" in page
    assert phone.get("/panel/").status_code == 200                       # telefonda panelga kirdi
    assert type(client)().get(f"/m/{key.code}/").status_code == 410       # ikkinchi marta ishlamaydi


def test_phone_qr_ambulance_goes_to_103(client, env):  # noqa: F811
    env["ca"].kind = Clinic.AMBULANCE
    env["ca"].save()
    _doctor_login(client, env["doc"], "brig2")
    client.post(f"/panel/telefon/{env['doc'].pk}/qr/")
    key = ExtensionKey.objects.get(purpose=ExtensionKey.MOBILE)
    phone = type(client)()
    phone.get(f"/m/{key.code}/")
    page = phone.get("/m/").content.decode()
    assert "/103/manifest.webmanifest" in page and 'href="/103/"' in page


def test_icons_sw_privacy(client, db):
    r = client.get("/ilova-ikonka/103-192.png")
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert client.get("/ilova-ikonka/x-192.png").status_code == 404
    assert "fetch" in client.get("/sw.js").content.decode()
    assert "Maxfiylik siyosati" in client.get("/maxfiylik/").content.decode()
    icons = client.get("/panel/manifest.webmanifest").json()["icons"]
    assert {i["sizes"] for i in icons} >= {"192x192", "512x512"}


def test_store_zip(tmp_path):
    import importlib.util
    import zipfile
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("bs", Path(__file__).resolve().parents[2] / "desktop/store/build_store.py")
    bs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bs)
    out, _ = bs.build("https://qabul.example.uz", out=tmp_path / "s.zip")
    z = zipfile.ZipFile(out)
    assert "manifest.json" in z.namelist()                              # zip ildizida
    assert 'const DEFAULT_SERVER = "https://qabul.example.uz";' in z.read("panel.js").decode()
    assert "tabs" not in json.loads(z.read("manifest.json"))["permissions"]
    try:
        bs.build("http://1.2.3.4", out=tmp_path / "x.zip")
        assert False
    except SystemExit:
        pass


def test_everything_points_to_central_backend(client, env, settings):  # noqa: F811
    """Shifoxona qaysi manzildan kirmasin, kengaytma va telefon faqat markaziy backendga ulanadi."""
    import zipfile
    settings.BACKEND_URL = "https://qabul.markaz.uz"
    _doctor_login(client, env["doc"], "dr_c")
    z = zipfile.ZipFile(io.BytesIO(client.get("/panel/kengaytma/qabul-ai-kengaytma.zip").content))
    assert 'const DEFAULT_SERVER = "https://qabul.markaz.uz";' in z.read("qabul-ai-kengaytma/panel.js").decode()
    assert "https://qabul.markaz.uz" in client.get("/panel/kengaytma/").content.decode()
    client.post(f"/panel/telefon/{env['doc'].pk}/qr/")
    key = ExtensionKey.objects.get(purpose=ExtensionKey.MOBILE)
    assert f"https://qabul.markaz.uz/m/{key.code}/" in client.get("/panel/telefon/").content.decode()
