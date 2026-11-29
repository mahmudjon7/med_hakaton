"""Klinika subdomeni (<slug>.BASE_DOMAIN) va AI-kotib obuna cheklovi."""
import datetime as dt

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.middleware import clinic_slug_from_host
from core.models import ClinicStaff, DoctorBotKey
from core.tests.test_bot_doctor import H, SECRET, FakeScribeLLM, link
from core.tests.test_scribe import make
from superpanel.forms import ClinicForm

BASE = "byteforce-team.uz"


@pytest.fixture
def env(client, db, settings):
    settings.BASE_DOMAIN = BASE
    settings.ALLOWED_HOSTS = ["*"]
    ca, ba = make("a")
    cb, bb = make("b")
    admin_a = User.objects.create_user("admin_a", password="x-test-pass-123")
    ClinicStaff.objects.create(user=admin_a, clinic=ca)
    owner = User.objects.create_superuser("egasi", password="x-test-pass-123")
    return {"ca": ca, "cb": cb, "ba": ba, "admin_a": admin_a, "owner": owner}


def host(slug):
    return {"HTTP_HOST": f"{slug}.{BASE}"}


def test_slug_from_host():
    assert clinic_slug_from_host("klinika-1.byteforce-team.uz", BASE) == "klinika-1"
    assert clinic_slug_from_host("Klinika-1.Byteforce-Team.uz:443", BASE) == "klinika-1"
    assert clinic_slug_from_host(BASE, BASE) is None
    assert clinic_slug_from_host("www." + BASE, BASE) is None
    assert clinic_slug_from_host("a.b." + BASE, BASE) is None
    assert clinic_slug_from_host("evil.com", BASE) is None
    assert clinic_slug_from_host("a." + BASE, "") is None  # BASE_DOMAIN bo'sh — o'chiq


def test_subdomain_home_is_clinic_chat_and_main_is_landing(client, env):
    page = client.get("/", **host("a")).content.decode()
    assert "Klinika a" in page
    main = client.get("/", HTTP_HOST=BASE)
    assert main.status_code == 200 and "<title>Klinika a" not in main.content.decode()
    assert client.get("/ai/", **host("a")).status_code == 302          # subdomenda AI chat = shu klinika
    assert client.get("/", **host("yoq")).status_code == 404           # noma'lum klinika


def test_subdomain_admin_goes_to_own_panel(client, env):
    r = client.get("/admin/", **host("a"))
    assert r.status_code == 302 and r.url.endswith("/panel/")
    client.force_login(env["admin_a"])
    assert client.get("/panel/", **host("a")).status_code == 200


def test_other_clinic_staff_is_logged_out_on_foreign_subdomain(client, env):
    client.force_login(env["admin_a"])
    r = client.get("/panel/", **host("b"))
    assert r.status_code == 302 and "login" in r.url
    assert "_auth_user_id" not in client.session                     # aylanib qolmaydi — chiqarildi
    page = client.get(r.url, **host("b")).content.decode()
    assert "Klinika b" in page                                         # tushuntirish xabari


def test_superuser_on_subdomain_works_in_that_clinic(client, env):
    client.force_login(env["owner"])
    page = client.get("/panel/", **host("b")).content.decode()
    assert "Klinika b" in page


def test_tls_check(client, env):
    ok = lambda d: client.get("/api/tls-check", {"domain": d}).status_code
    assert ok(BASE) == 200 and ok("www." + BASE) == 200 and ok("a." + BASE) == 200
    assert ok("yoq." + BASE) == 404 and ok("evil.com") == 404 and ok("") == 404


def test_clinic_slug_validation(db):
    def errors(slug):
        f = ClinicForm(data={"name": "X", "slug": slug, "monthly_price": 0})
        f.is_valid()
        return f.errors.get("slug")
    assert errors("klinika-1") is None
    assert errors("Klinika_1") and errors("-ab") and errors("www") and errors("admin")


def test_scribe_blocked_when_subscription_expired(client, env, settings, monkeypatch):
    ca = env["ca"]
    ca.paid_until = timezone.localdate() - dt.timedelta(days=2)
    ca.save()
    client.force_login(env["admin_a"])
    r = client.post(f"/panel/bookings/{env['ba'].id}/note/process/", {"transcript": "Bemor: boshim og'riyapti" * 3})
    assert r.status_code == 402 and "obuna" in r.json()["error"]
    # bot orqali ham
    settings.BOT_SHARED_SECRET = SECRET
    fake = FakeScribeLLM()

    class Svc:
        llm = fake
    monkeypatch.setattr("core.bot_api.get_service", lambda: Svc)
    doc = env["ba"].slot.doctor
    assert link(client, ca, "777", DoctorBotKey.issue(doc).code)["ok"]
    f = SimpleUploadedFile("voice.ogg", b"\x00" * 4000, content_type="audio/ogg")
    r = client.post("/api/bot/scribe", {"clinic": ca.slug, "user_id": "777", "mime": "audio/ogg", "audio": f}, **H)
    assert r.status_code == 402 and fake.calls == []                  # AI chaqirilmadi
