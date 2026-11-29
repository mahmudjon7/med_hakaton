"""Bemorlar sayti va ochiq API."""
import datetime as dt
import json

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from core.models import Booking, Clinic, Doctor, Slot, Specialty
from core.services import scheduling


def make_clinic(slug, doctor="Dr. Sayt", **kw):
    c = Clinic.objects.create(name=f"Klinika {slug}", slug=slug, address="Chilonzor 1", phone="+998712000000", **kw)
    sp = Specialty.objects.create(clinic=c, name="Terapevt", required_docs="- Pasport")
    d = Doctor.objects.create(full_name=doctor, specialty=sp, work_days="0,1,2,3,4,5,6", slot_minutes=20)
    scheduling.generate_slots(d, timezone.localdate(), 5)
    return c, d


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def site(db):
    return make_clinic("sayt")


def tomorrow_slot(doctor, hour=10):
    day = timezone.localdate() + dt.timedelta(days=1)
    return Slot.objects.get(doctor=doctor, date=day, start_time=dt.time(hour))


def book(client, slug, slot_id, name="Sayt Bemor", phone="90 123 45 67"):
    return client.post(f"/api/public/c/{slug}/book", data=json.dumps({"slot_id": slot_id, "name": name, "phone": phone}),
                       content_type="application/json")


def test_home_lists_only_open_clinics(client, site):
    make_clinic("toxtagan", doctor="Dr. X", active=False)
    make_clinic("qarzdor", doctor="Dr. Y", paid_until=timezone.localdate() - dt.timedelta(days=1))
    Clinic.objects.create(name="Shifokorsiz", slug="bosh")
    # Bosh sahifa endi faqat AI chat; yo'naltiruvchi AI ham faqat ochiq klinikalarni ko'radi
    from core.services.router import public_clinics
    assert [c.slug for c in public_clinics()] == ["sayt"]
    assert [c["slug"] for c in client.get("/api/public/clinics").json()["clinics"]] == ["sayt"]


def test_clinic_api_has_no_patient_data(client, site):
    c, d = site
    scheduling.book_slot(tomorrow_slot(d).id, "Maxfiy Bemor", "+998901112233")
    body = json.dumps(client.get("/api/public/c/sayt").json())
    days = json.dumps(client.get(f"/api/public/c/sayt/days?doctor={d.id}").json())
    slots = json.dumps(client.get(f"/api/public/c/sayt/slots?doctor={d.id}&date={tomorrow_slot(d).date}").json())
    for text in (body, days, slots):
        assert "Maxfiy" not in text and "901112233" not in text
    assert "Dr. Sayt" in body


def test_days_and_slots(client, site):
    c, d = site
    days = client.get(f"/api/public/c/sayt/days?doctor={d.id}").json()["days"]
    assert len(days) == 14 and days[1]["free"] == 21  # 09-17, tushlik 13-14, 20 daqiqa
    slots = client.get(f"/api/public/c/sayt/slots?doctor={d.id}&date={days[1]['date']}").json()["slots"]
    assert slots[0]["time"] == "09:00" and slots[0]["minutes"] == 20


def test_book_from_site(client, site):
    c, d = site
    s = tomorrow_slot(d)
    r = book(client, "sayt", s.id)
    data = r.json()
    assert r.status_code == 200 and data["ok"] and data["booking"]["time"] == "10:00"
    assert data["booking"]["address"] == "Chilonzor 1" and "Pasport" in data["booking"]["docs"]
    b = Booking.objects.get()
    assert b.channel == "site" and b.phone == "+998901234567" and b.get_channel_display() == "Veb-sayt"
    r = book(client, "sayt", s.id, phone="+998907654321")
    assert r.status_code == 409 and r.json()["error"] == "slot_taken"


def test_book_validation(client, site):
    c, d = site
    s = tomorrow_slot(d)
    assert book(client, "sayt", s.id, phone="123").json()["error"] == "invalid_phone"
    assert book(client, "sayt", s.id, name="A").json()["error"] == "invalid_name"
    assert client.post("/api/public/c/sayt/book", data="{bad", content_type="application/json").status_code == 400
    assert not Booking.objects.exists()


def test_cannot_book_other_clinics_slot(client, site):
    other, od = make_clinic("boshqa", doctor="Dr. Boshqa")
    r = book(client, "sayt", tomorrow_slot(od).id)
    assert r.status_code == 404 and not Booking.objects.exists()
    assert client.get(f"/api/public/c/sayt/days?doctor={od.id}").status_code == 404


def test_stopped_clinic_rejects_booking(client, site):
    c, d = site
    c.active = False
    c.save()
    assert book(client, "sayt", tomorrow_slot(d).id).status_code == 403
    assert "vaqtincha to'xtatilgan" in client.get("/k/sayt/").content.decode()


def test_phone_limit(client, site):
    c, d = site
    for h in (9, 10, 11):
        assert book(client, "sayt", tomorrow_slot(d, h).id).json()["ok"]
    r = book(client, "sayt", tomorrow_slot(d, 12).id)
    assert r.status_code == 409 and r.json()["error"] == "too_many"


def test_ip_rate_limit(client, site, monkeypatch):
    monkeypatch.setattr("public.api.BOOKINGS_PER_IP_HOUR", 2)
    c, d = site
    codes = [book(client, "sayt", tomorrow_slot(d, h).id, phone=f"+99890000000{h % 10}").status_code for h in (9, 10, 11)]
    assert codes == [200, 200, 429]


def test_booking_requires_csrf(site):
    c, d = site
    strict = Client(enforce_csrf_checks=True)
    assert book(strict, "sayt", tomorrow_slot(d).id).status_code == 403
    strict.get("/k/sayt/")  # sahifa csrftoken cookie beradi
    token = strict.cookies["csrftoken"].value
    r = strict.post("/api/public/c/sayt/book", data=json.dumps(
        {"slot_id": tomorrow_slot(d).id, "name": "Sayt Bemor", "phone": "901234567"}),
        content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert r.status_code == 200


def test_clinic_page_renders(client, site):
    page = client.get("/k/sayt/?usul=forma").content.decode()
    assert "Klinika sayt" in page and "Dr. Sayt" in page and 'var SLUG = "sayt"' in page
    assert client.get("/k/yoq/").status_code == 404


def test_clinic_site_is_only_ai_chat(client, site):
    """Klinika sahifasi = faqat AI chat: qo'shimcha bloklar yo'q, AI faqat shu klinikaga yozadi."""
    page = client.get("/k/sayt/").content.decode()
    assert 'id="aiLog"' in page and "/api/chat" in page and 'slug: "sayt"' in page
    assert "AI yordamchisiman" in page                       # salomlashuv darhol chiqadi
    for gone in ("Qanday ishlaydi", "Shifokorlarimiz", "data-ask=", "Qayeringiz"):
        assert gone not in page, gone
    assert "Klinika sayt" in page.split("</header>")[0]       # sarlavha klinika nomi bilan
    assert 'id="aiLoc" type="button" hidden' in page          # joylashuv tugmasi kerak emas


def test_full_screen_chat_uses_same_component(client, site):
    page = client.get("/c/sayt/chat/").content.decode()
    assert 'class="ai full"' in page and "Klinika sayt" in page


def test_site_booking_appears_in_panel_feed(client, site):
    from django.contrib.auth.models import User
    from core.models import ClinicStaff
    c, d = site
    book(client, "sayt", tomorrow_slot(d).id, name="Saytdan Kelgan")
    u = User.objects.create_user("sayt_admin", password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=c)
    client.force_login(u)
    page = client.get("/panel/").content.decode()
    assert "Saytdan Kelgan" in page and "Veb-sayt" in page


def test_csrf_endpoint_for_spa(site):
    """React/SPA: /api/public/csrf cookie beradi, shu token bilan book ishlaydi."""
    c, d = site
    spa = Client(enforce_csrf_checks=True)
    assert spa.get("/api/public/csrf").json() == {"ok": True}
    token = spa.cookies["csrftoken"].value
    r = spa.post("/api/public/c/sayt/book", data=json.dumps(
        {"slot_id": tomorrow_slot(d).id, "name": "SPA Bemor", "phone": "901234567"}),
        content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert r.status_code == 200 and r.json()["ok"]
