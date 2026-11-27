import datetime as dt

import pytest
from django.contrib.auth.models import User
from django.utils import timezone

from core.models import Booking, Clinic, ClinicStaff, Doctor, Slot, Specialty
from core.services import scheduling


@pytest.fixture
def clinic(db):
    return Clinic.objects.create(name="Panel klinika", slug="panel-k", address="Manzil")


@pytest.fixture
def staff(client, clinic):
    user = User.objects.create_user("admin_test", password="x-test-pass-123")
    ClinicStaff.objects.create(user=user, clinic=clinic)
    client.force_login(user)
    return user


@pytest.fixture
def spec(clinic):
    return Specialty.objects.create(clinic=clinic, name="Terapevt", required_docs="- Pasport")


def doctor_post(spec, **over):
    data = {
        "full_name": "Dr. Yangi", "specialty_name": spec.name, "slot_minutes": 20,
        "work_start": "09:00", "work_end": "12:00", "lunch_start": "", "lunch_end": "",
        "work_days": ["0", "1", "2", "3", "4", "5", "6"], "active": "on",
    }
    data.update(over)
    return data


def test_panel_requires_staff(client, db):
    for url in ["/panel/", "/panel/doctors/", "/panel/specialties/"]:
        r = client.get(url)
        assert r.status_code == 302 and "/panel/login/" in r["Location"]
    User.objects.create_user("oddiy", password="x-test-pass-123", is_staff=True)  # klinikaga biriktirilmagan
    client.login(username="oddiy", password="x-test-pass-123")
    assert client.get("/panel/").status_code == 302


def test_pages_render(client, staff, spec):
    d = Doctor.objects.create(full_name="Dr. A", specialty=spec)
    scheduling.generate_slots(d, days=3)
    for url in ["/panel/", "/panel/doctors/", "/panel/doctors/new/", f"/panel/doctors/{d.id}/edit/",
                f"/panel/doctors/{d.id}/schedule/", "/panel/specialties/", "/panel/specialties/new/",
                "/panel/login/"]:
        assert client.get(url).status_code in (200, 302), url


def test_create_doctor_generates_20_min_slots(client, staff, spec):
    r = client.post("/panel/doctors/new/", doctor_post(spec))
    d = Doctor.objects.get(full_name="Dr. Yangi")
    assert r.status_code == 302 and r["Location"].endswith(f"/panel/doctors/{d.id}/schedule/")
    day = timezone.localdate() + dt.timedelta(days=1)
    times = [s.start_time.strftime("%H:%M") for s in Slot.objects.filter(doctor=d, date=day)]
    assert times == ["09:00", "09:20", "09:40", "10:00", "10:20", "10:40", "11:00", "11:20", "11:40"]
    assert d.workdays == set(range(7))


def test_edit_duration_keeps_booking(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec, slot_minutes=60))
    d = Doctor.objects.get()
    day = timezone.localdate() + dt.timedelta(days=1)
    slot = Slot.objects.get(doctor=d, date=day, start_time=dt.time(10))
    assert scheduling.book_slot(slot.id, "Bemor", "+998901234567")["ok"]
    client.post(f"/panel/doctors/{d.id}/edit/", doctor_post(spec, slot_minutes=20))
    slot.refresh_from_db()
    assert slot.status == "booked" and slot.duration_minutes == 60
    times = [s.start_time.strftime("%H:%M") for s in Slot.objects.filter(doctor=d, date=day).order_by("start_time")]
    assert times == ["09:00", "09:20", "09:40", "10:00", "11:00", "11:20", "11:40"]


@pytest.mark.parametrize("over,field", [
    ({"work_start": "12:00", "work_end": "09:00"}, "work_end"),
    ({"lunch_start": "10:00"}, "lunch_end"),
    ({"lunch_start": "07:00", "lunch_end": "08:00"}, "lunch_start"),
    ({"slot_minutes": 2}, "slot_minutes"),
    ({"slot_minutes": 240}, "slot_minutes"),  # 3 soatlik ish vaqtiga sig'maydi
    ({"work_days": []}, "work_days"),
])
def test_doctor_form_validation(client, staff, spec, over, field):
    r = client.post("/panel/doctors/new/", doctor_post(spec, **over))
    assert r.status_code == 200
    assert field in r.context["form"].errors
    assert not Doctor.objects.exists()


def test_delete_doctor_without_history(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec))
    d = Doctor.objects.get()
    client.post(f"/panel/doctors/{d.id}/delete/")
    assert not Doctor.objects.exists() and not Slot.objects.exists()


def test_delete_doctor_with_bookings_deactivates(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec))
    d = Doctor.objects.get()
    day = timezone.localdate() + dt.timedelta(days=1)
    slot = Slot.objects.get(doctor=d, date=day, start_time=dt.time(9))
    scheduling.book_slot(slot.id, "Bemor", "+998901234567")
    r = client.post(f"/panel/doctors/{d.id}/delete/", follow=True)
    d.refresh_from_db()
    assert d.active is False
    assert Booking.objects.filter(status="active").count() == 1  # bemor yozuvi o'chmadi
    assert not Slot.objects.filter(doctor=d, status="free").exists()  # yangi yozuv yo'q
    assert scheduling.find_free_slots(spec.id, day) == []
    assert "1 ta oldindan yozilgan bemor" in r.content.decode()


def test_block_and_unblock_slot(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec))
    day = timezone.localdate() + dt.timedelta(days=1)
    slot = Slot.objects.get(date=day, start_time=dt.time(9, 20))
    client.post(f"/panel/slots/{slot.id}/toggle/")
    assert "09:20" not in [x["time"] for x in scheduling.find_free_slots(spec.id, day)]
    client.post(f"/panel/slots/{slot.id}/toggle/")
    assert "09:20" in [x["time"] for x in scheduling.find_free_slots(spec.id, day)]


def test_cancel_booking_from_dashboard(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec))
    day = timezone.localdate() + dt.timedelta(days=1)
    slot = Slot.objects.get(date=day, start_time=dt.time(9))
    r = scheduling.book_slot(slot.id, "Bemor", "+998901234567")
    page = client.get(f"/panel/?date={day.isoformat()}").content.decode()
    assert "Bemor" in page and "+998901234567" in page
    client.post(f"/panel/bookings/{r['booking_id']}/cancel/")
    slot.refresh_from_db()
    assert slot.status == "free" and Booking.objects.get().status == "cancelled"


def test_specialty_crud(client, staff, clinic):
    client.post("/panel/specialties/new/", {"name": "Nevrolog", "required_docs": "- Pasport"})
    s = Specialty.objects.get(name="Nevrolog")
    assert s.clinic == clinic
    Doctor.objects.create(full_name="Dr. N", specialty=s)
    client.post(f"/panel/specialties/{s.id}/delete/")
    assert Specialty.objects.filter(id=s.id).exists()  # shifokori bor — o'chmaydi
    Doctor.objects.all().delete()
    client.post(f"/panel/specialties/{s.id}/delete/")
    assert not Specialty.objects.filter(id=s.id).exists()


def test_csv_export(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec))
    day = timezone.localdate() + dt.timedelta(days=1)
    scheduling.book_slot(Slot.objects.get(date=day, start_time=dt.time(9)).id, "O'g'il Bemor", "+998901234567")
    r = client.get(f"/panel/export.csv?from={day}&to={day}")
    body = r.content.decode("utf-8")
    assert body.startswith("﻿") and "O'g'il Bemor" in body and ",20," in body


def test_live_stamp_changes_on_new_booking(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec))
    first = client.get("/panel/live/").json()
    day = timezone.localdate() + dt.timedelta(days=1)
    r = scheduling.book_slot(Slot.objects.get(date=day, start_time=dt.time(9)).id, "Bot Bemor", "+998901234567", "telegram")
    second = client.get("/panel/live/").json()
    assert first["stamp"] != second["stamp"] and second["last_id"] == r["booking_id"]
    page = client.get(f"/panel/?date={day}").content.decode()
    assert f'data-booking-id="{r["booking_id"]}"' in page and "Telegram" in page


def test_live_requires_staff(client, db):
    assert client.get("/panel/live/").status_code == 302


def test_seed_refuses_when_real_conversations_exist(clinic):
    from django.core.management import CommandError, call_command
    from core.models import Conversation
    call_command("seed_demo")
    demo = Clinic.objects.get(slug="demo")
    Conversation.objects.create(clinic=demo, channel="telegram", external_id="123")
    with pytest.raises(CommandError):
        call_command("seed_demo")
    call_command("seed_demo", "--force")
    assert Booking.objects.exists()


def test_doctor_with_new_typed_specialty(client, staff, clinic):
    r = client.post("/panel/doctors/new/", doctor_post(Specialty(name="x"), specialty_name="  nevrolog  "))
    assert r.status_code == 302
    d = Doctor.objects.get()
    assert d.specialty.name == "Nevrolog" and "Pasport" in d.specialty.required_docs
    # mavjud nom katta-kichik harfdan qat'i nazar qayta ishlatiladi
    client.post("/panel/doctors/new/", doctor_post(Specialty(name="x"), full_name="Dr. Ikki", specialty_name="NEVROLOG"))
    assert Specialty.objects.count() == 1 and Doctor.objects.count() == 2


def test_doctor_form_shows_specialty_suggestions(client, staff, spec):
    page = client.get("/panel/doctors/new/").content.decode()
    assert 'list="specialty-list"' in page and '<option value="Terapevt">' in page


def test_bot_lists_only_staffed_specialties(clinic):
    from core.services.tools import dispatch
    empty = Specialty.objects.create(clinic=clinic, name="Bo'sh")
    assert dispatch("list_specialties", {}, {})["specialties"] == []
    staffed = Specialty.objects.create(clinic=clinic, name="LOR")
    Doctor.objects.create(full_name="Dr. L", specialty=staffed)
    assert dispatch("list_specialties", {}, {})["specialties"] == [{"id": staffed.id, "name": "LOR"}]
    assert empty.id not in [x["id"] for x in dispatch("list_specialties", {}, {})["specialties"]]


def test_dashboard_shows_recent_bookings_for_other_days(client, staff, spec):
    client.post("/panel/doctors/new/", doctor_post(spec))
    day = timezone.localdate() + dt.timedelta(days=5)
    scheduling.book_slot(Slot.objects.get(date=day, start_time=dt.time(9)).id, "Uzoq Kun Bemor", "+998901234567", "telegram")
    page = client.get("/panel/").content.decode()  # bugungi kun ochiq
    assert "Uzoq Kun Bemor" in page and "Yangi yozilganlar" in page
