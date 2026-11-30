"""Hakamlar uchun parolsiz demo: bir bosishda kirish; platforma demosi faqat ko'rish, token ko'rinmaydi."""
import pytest
from django.contrib.auth.models import User

from core.models import Clinic, ClinicStaff
from core.tests.test_scribe import make

TOKEN = "123456789:AAFakeTokenForTestsOnly_abcdefghijklmn"


@pytest.fixture
def env(db, settings):
    settings.DEMO_OPEN = True
    ca, ba = make("demo")
    ca.telegram_bot_token = TOKEN
    ca.save()
    admin = User.objects.create_user("hakam")
    ClinicStaff.objects.create(user=admin, clinic=ca)
    doc_user = User.objects.create_user("hakam_shifokor")
    ClinicStaff.objects.create(user=doc_user, clinic=ca, role=ClinicStaff.DOCTOR, doctor=ba.slot.doctor)
    User.objects.create_superuser("hakam_platforma", password="x-test-pass-123")
    real_owner = User.objects.create_superuser("egasi", password="x-test-pass-123")
    return {"ca": ca, "owner": real_owner}


def test_landing_shows_demo_buttons_only_when_open(client, env, settings):
    page = client.get("/").content.decode()
    assert "/demo/klinika/" in page and "/demo/shifokor/" in page and "/demo/platforma/" in page
    settings.DEMO_OPEN = False
    assert "/demo/klinika/" not in client.get("/").content.decode()
    assert client.get("/demo/klinika/").status_code == 404


@pytest.mark.parametrize("role,target", [("klinika", "/panel/"), ("shifokor", "/panel/notes/"), ("platforma", "/super/")])
def test_one_click_entry(client, env, role, target):
    r = client.get(f"/demo/{role}/")
    assert r.status_code == 302 and r.url == target
    assert client.get(target).status_code == 200


def test_unknown_role_404(client, env):
    assert client.get("/demo/egasi/").status_code == 404


def test_platform_demo_can_edit_but_secrets_are_locked(client, env):
    client.get("/demo/platforma/")
    ca = env["ca"]
    page = client.get(f"/super/clinics/{ca.id}/").content.decode()
    assert TOKEN not in page
    # asosiy demo klinikani to'xtatib bo'lmaydi
    client.post(f"/super/clinics/{ca.id}/toggle/", {"next": "/super/"})
    ca.refresh_from_db()
    assert ca.active
    # boshqa klinika: o'zgartirish ishlaydi
    other = Clinic.objects.create(name="Sinov", slug="sinov")
    client.post(f"/super/clinics/{other.id}/toggle/", {"next": "/super/"})
    other.refresh_from_db()
    assert not other.active
    # nomni o'zgartirish ishlaydi, token esa yuborilsa ham o'zgarmaydi
    client.post(f"/super/clinics/{ca.id}/", {"name": "Yangi nom", "slug": "boshqa", "monthly_price": 0, "active": "",
                                            "telegram_bot_token": "999:AAhacked_hacked_hacked_hacked_hacked"})
    ca.refresh_from_db()
    assert ca.name == "Yangi nom" and ca.telegram_bot_token == TOKEN and ca.slug == "demo" and ca.active
    assert client.get("/django-admin/").status_code in (302, 404)  # texnik admin yopiq


def test_demo_accounts_self_heal(client, env, monkeypatch):
    healed = []
    monkeypatch.setattr("core.demo.call_command", lambda *a, **k: healed.append(a))
    User.objects.filter(username="hakam_shifokor").update(is_active=False)   # kimdir "o'chirdi"
    client.get("/demo/shifokor/")
    assert healed == [("prepare_demo",)]
    healed.clear()
    client.get("/demo/klinika/")                                     # sog'lom — tiklash kerak emas
    assert healed == []


def test_snapshot_restore_refused_when_demo_closed(db, settings):
    from django.core.management import CommandError, call_command
    settings.DEMO_OPEN = False
    with pytest.raises(CommandError):
        call_command("demo_snapshot", "--restore")


def test_real_owner_not_restricted(client, env):
    client.force_login(env["owner"])
    ca = env["ca"]
    assert TOKEN in client.get(f"/super/clinics/{ca.id}/").content.decode()
    client.post(f"/super/clinics/{ca.id}/toggle/", {"next": "/super/"})
    ca.refresh_from_db()
    assert not ca.active


def test_jury_button_opens_requested_page(client, env, settings):
    for path, user in [("/super/", "hakam_platforma"), ("/panel/notes/", "hakam_shifokor"), ("/panel/", "hakam")]:
        client.logout()
        login = client.get(path, follow=True)
        assert login.context["jury_url"]                                # kirish sahifasida tugma bor
        r = client.get(login.context["jury_url"], follow=True)
        assert r.status_code == 200 and r.context["user"].username == user, path
        assert r.request["PATH_INFO"] == path
    # boshqa klinika subdomenida tugma yo'q
    settings.BASE_DOMAIN = "byteforce-team.uz"
    settings.ALLOWED_HOSTS = ["*"]
    Clinic.objects.create(name="Boshqa", slug="boshqa")
    client.logout()
    r = client.get("/panel/login/", HTTP_HOST="boshqa.byteforce-team.uz")
    assert "jury_url" not in r.context or not r.context["jury_url"]


def test_login_page_offers_passwordless_demo(client, env, settings):
    page = client.get("/panel/login/?next=/super/").content.decode()
    assert "Hakam bo" in page and "/demo/platforma/" in page
    settings.DEMO_OPEN = False
    assert "Hakam bo" not in client.get("/panel/login/").content.decode()


class _FakeScribe:
    def __init__(self):
        self.calls = []

    def scribe(self, audio_bytes=None, mime_type="audio/wav", transcript=None, style=""):
        self.calls.append("audio" if audio_bytes else "text")
        return {"transcript": "Shifokor: Bosim 165/100.\nBemor: Boshim og'riyapti.", "complaint": "bosh og'rig'i",
                "diagnosis": "", "icd10": "", "vitals": {"bp": "165/100"}, "medications": []}


def test_demo_scribe_text_audio_and_limits(client, env, settings, monkeypatch):
    from django.core.cache import cache
    from django.core.files.uploadedfile import SimpleUploadedFile
    cache.clear()
    fake = _FakeScribe()
    monkeypatch.setattr("panel.views._scribe_llm", lambda: fake)
    r = client.post("/api/demo-scribe", {"transcript": "Shifokor: Nimadan shikoyat qilyapsiz? Bemor: boshim"})
    assert r.status_code == 200 and r.json()["vitals"]["bp"] == "165/100"
    f = SimpleUploadedFile("q.wav", b"\x00" * 4000, content_type="audio/wav")
    assert client.post("/api/demo-scribe", {"audio": f}).status_code == 200
    assert client.post("/api/demo-scribe", {"transcript": "qisqa"}).status_code == 400
    assert fake.calls == ["text", "audio"]
    # daqiqasiga 4 tadan ortiq — 429
    assert client.post("/api/demo-scribe", {"transcript": "x" * 30}).status_code == 200
    assert client.post("/api/demo-scribe", {"transcript": "x" * 30}).status_code == 429
    # hech narsa saqlanmaydi
    from core.models import VisitNote
    assert not VisitNote.objects.exists()
    settings.DEMO_OPEN = False
    cache.clear()
    assert client.post("/api/demo-scribe", {"transcript": "x" * 30}).status_code == 404


def test_landing_has_voice_widget_when_demo_open(client, env, settings):
    page = client.get("/").content.decode()
    assert 'id="mic"' in page and "/api/demo-scribe" in page
    settings.DEMO_OPEN = False
    assert 'id="mic"' not in client.get("/").content.decode()


def test_demo_role_switch_bar(client, env):
    client.get("/demo/klinika/")
    page = client.get("/panel/").content.decode()
    assert 'class="demo-bar"' in page and "/demo/shifokor/" in page and "/demo/platforma/" in page
    client.force_login(env["owner"])                                  # haqiqiy egasi — qator yo'q
    assert 'class="demo-bar"' not in client.get("/panel/").content.decode()


def test_ai_scribe_key_everywhere(client, env):
    from core.models import DoctorBotKey
    env["ca"].telegram_bot_username = "demo_bot"
    env["ca"].save()
    # landing va AI chatda kalit yo'q — faqat tizimga kirgan akkauntlar (panellar) uchun
    for path in ("/", "/ai/"):
        assert "/demo/kalit/" not in client.get(path).content.decode(), path
    # bir bosishda: demo shifokor + kalit "Yozuvlar" sahifasida, deep-link bilan
    r = client.get("/demo/kalit/", follow=True)
    assert r.request["PATH_INFO"] == "/panel/notes/"
    code = DoctorBotKey.objects.latest("id").code
    page = r.content.decode()
    assert code in page and f"t.me/demo_bot?start={code}" in page
    # panelning har sahifasida «AI-kotib kaliti» (shifokor)
    for path in ("/panel/", "/panel/notes/"):
        assert "AI-kotib </span>kaliti" in client.get(path).content.decode(), path
    # klinika admini: ro'yxatda har shifokorga «Bot kaliti», kalit shifokor sahifasida chiqadi
    client.get("/demo/klinika/")
    lst = client.get("/panel/doctors/").content.decode()
    assert "Bot kaliti" in lst and "AI-kotib </span>kaliti" in lst
    doc = env["ca"].specialties.first().doctors.first()
    r = client.post(f"/panel/doctors/{doc.pk}/bot-key/")
    assert r.status_code == 302 and r.url.endswith(f"/panel/doctors/{doc.pk}/access/#bot")


def test_key_button_for_platform_owner(client, env):
    client.get("/demo/platforma/")
    page = client.get("/super/").content.decode()
    assert "AI-kotib </span>kaliti" in page
    r = client.get("/panel/doctors/", follow=True)                    # klinika tanlanmagan -> yo'riqnoma
    assert r.request["PATH_INFO"] == "/super/" and "Bot kaliti" in r.content.decode()
