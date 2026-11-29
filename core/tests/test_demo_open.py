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


def test_platform_demo_is_readonly_and_hides_token(client, env):
    client.get("/demo/platforma/")
    ca = env["ca"]
    page = client.get(f"/super/clinics/{ca.id}/").content.decode()
    assert TOKEN not in page
    r = client.post(f"/super/clinics/{ca.id}/toggle/", {"next": "/super/"})
    assert r.status_code == 302
    ca.refresh_from_db()
    assert ca.active                                              # o'zgarmadi
    client.post(f"/super/clinics/{ca.id}/", {"name": "Buzildi", "slug": "demo", "monthly_price": 0})
    ca.refresh_from_db()
    assert ca.name != "Buzildi"
    assert client.get("/django-admin/").status_code == 302         # texnik admin yopiq
    # klinika paneliga kirib ko'rish mumkin
    assert client.post(f"/super/clinics/{ca.id}/enter/").status_code == 302
    assert client.get("/panel/").status_code == 200


def test_real_owner_not_restricted(client, env):
    client.force_login(env["owner"])
    ca = env["ca"]
    assert TOKEN in client.get(f"/super/clinics/{ca.id}/").content.decode()
    client.post(f"/super/clinics/{ca.id}/toggle/", {"next": "/super/"})
    ca.refresh_from_db()
    assert not ca.active
