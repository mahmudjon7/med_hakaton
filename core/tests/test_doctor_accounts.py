"""Klinika admini shifokorga panelga kirish beradi; shifokor faqat o'zini ko'radi va o'z ma'lumotini to'ldiradi."""
import datetime as dt
import re

import pytest
from django.contrib.auth.models import User
from django.utils import timezone

from core.models import Booking, ClinicStaff, Doctor, Slot, Specialty, VisitNote
from core.services import scheduling
from core.services.chat import build_system_prompt
from core.tests.test_scribe import make  # klinika + shifokor + qabul


@pytest.fixture
def setup(client, db):
    ca, ba = make("a")
    cb, bb = make("b")
    sp = Specialty.objects.get(clinic=ca)
    other_doc = Doctor.objects.create(full_name="Dr. Boshqa", specialty=sp, work_days="0,1,2,3,4,5,6")
    scheduling.generate_slots(other_doc, timezone.localdate(), 3)
    slot = other_doc.slots.filter(date=timezone.localdate() + dt.timedelta(days=1), status="free").first()
    other_booking = Booking.objects.get(id=scheduling.book_slot(slot.id, "Maxfiy Bemor", "+998901112233")["booking_id"])
    admin = User.objects.create_user("admin_a", password="x-test-pass-123")
    ClinicStaff.objects.create(user=admin, clinic=ca)
    return {"ca": ca, "ba": ba, "bb": bb, "doc": ba.slot.doctor, "other_doc": other_doc,
            "other_booking": other_booking, "admin": admin}


def give_access(client, s, username="doktor1"):
    client.force_login(s["admin"])
    r = client.post(f"/panel/doctors/{s['doc'].id}/access/", {"action": "create", "username": username})
    assert r.status_code == 302
    page = client.get(f"/panel/doctors/{s['doc'].id}/access/").content.decode()
    password = re.search(r"Parol</dt><dd><code>([^<]+)</code>", page).group(1)
    client.logout()
    return password


def test_admin_gives_access_and_doctor_logs_in(client, setup):
    password = give_access(client, setup)
    staff = ClinicStaff.objects.get(user__username="doktor1")
    assert staff.role == ClinicStaff.DOCTOR and staff.doctor == setup["doc"] and staff.clinic == setup["ca"]
    # parol faqat bir marta ko'rsatiladi
    client.force_login(setup["admin"])
    assert "Parol</dt>" not in client.get(f"/panel/doctors/{setup['doc'].id}/access/").content.decode()
    client.logout()
    assert client.login(username="doktor1", password=password)
    page = client.get("/panel/").content.decode()
    assert "shifokor paneli" in page and "Mening ma'lumotlarim" in page and "Mutaxassisliklar" not in page


def test_doctor_sees_only_own_data(client, setup):
    password = give_access(client, setup)
    client.login(username="doktor1", password=password)
    day = setup["ba"].slot.date.isoformat()
    page = client.get(f"/panel/?date={day}").content.decode()
    assert "Bemor a" in page and "Maxfiy Bemor" not in page
    od, ob = setup["other_doc"], setup["other_booking"]
    # boshqa shifokorning jadvali, tahriri, qabuli, yozuvi — yopiq
    assert client.get(f"/panel/doctors/{od.id}/schedule/").status_code == 404
    assert client.get(f"/panel/doctors/{od.id}/edit/").status_code == 404
    assert client.get(f"/panel/bookings/{ob.id}/note/").status_code == 404
    assert client.post(f"/panel/bookings/{ob.id}/cancel/").status_code == 404
    other_slot = od.slots.filter(status=Slot.FREE).first()
    assert client.post(f"/panel/slots/{other_slot.id}/toggle/").status_code == 404
    note = VisitNote.objects.create(booking=ob, complaint="Maxfiy shikoyat")
    assert client.get(f"/panel/notes/{note.id}.json").status_code == 404
    assert "Maxfiy" not in client.get("/panel/notes/").content.decode()
    assert "Maxfiy" not in client.get("/panel/export.csv").content.decode()
    # o'z jadvali ochiq
    assert client.get(f"/panel/doctors/{setup['doc'].id}/schedule/").status_code == 200


def test_doctor_cannot_use_admin_sections(client, setup):
    password = give_access(client, setup)
    client.login(username="doktor1", password=password)
    for url in ["/panel/doctors/", "/panel/specialties/", "/panel/specialties/new/",
                f"/panel/doctors/{setup['doc'].id}/access/"]:
        r = client.get(url)
        assert r.status_code == 302 and r.url == "/panel/", url
    assert client.post(f"/panel/doctors/{setup['other_doc'].id}/delete/").status_code == 302
    assert Doctor.objects.get(id=setup["other_doc"].id).active
    # "yangi shifokor" -> o'z sahifasiga
    assert client.get("/panel/doctors/new/").url == f"/panel/doctors/{setup['doc'].id}/edit/"


def test_doctor_edits_own_profile_but_not_specialty(client, setup):
    password = give_access(client, setup)
    client.login(username="doktor1", password=password)
    doc = setup["doc"]
    r = client.post(f"/panel/doctors/{doc.id}/edit/", {
        "full_name": "Dr. Aliyev Botir", "experience_years": 12, "about": "Bosh og'rig'i, qon bosimi. Rus tilida ham.",
        "slot_minutes": 20, "work_start": "09:00", "work_end": "15:00", "lunch_start": "", "lunch_end": "",
        "work_days": ["0", "1", "2"], "specialty_name": "Kardiolog", "active": ""})
    assert r.status_code == 302
    doc.refresh_from_db()
    assert doc.full_name == "Dr. Aliyev Botir" and doc.experience_years == 12 and doc.slot_minutes == 20
    assert doc.specialty.name == "Terapevt" and doc.active   # mutaxassislik va faollik o'zgarmadi
    # bot/sayt AI'si shifokor yozganini biladi
    p = build_system_prompt(clinic=setup["ca"])
    assert "Dr. Aliyev Botir (Terapevt): 12 yil tajriba; Bosh og'rig'i, qon bosimi" in p


def test_reset_and_remove_access(client, setup):
    old = give_access(client, setup)
    client.force_login(setup["admin"])
    client.post(f"/panel/doctors/{setup['doc'].id}/access/", {"action": "reset"})
    client.logout()
    assert not client.login(username="doktor1", password=old)
    client.force_login(setup["admin"])
    client.post(f"/panel/doctors/{setup['doc'].id}/access/", {"action": "remove"})
    assert not User.objects.filter(username="doktor1").exists()
    assert Doctor.objects.filter(id=setup["doc"].id).exists() and Booking.objects.filter(id=setup["ba"].id).exists()


def test_inactive_doctor_account_blocked(client, setup):
    password = give_access(client, setup)
    Doctor.objects.filter(id=setup["doc"].id).update(active=False)
    client.login(username="doktor1", password=password)
    r = client.get("/panel/")
    assert r.status_code == 302 and "login" in r.url


def test_duplicate_username_rejected(client, setup):
    client.force_login(setup["admin"])
    r = client.post(f"/panel/doctors/{setup['doc'].id}/access/", {"action": "create", "username": "admin_a"})
    assert "band" in r.content.decode() and not ClinicStaff.objects.filter(role="doctor").exists()


def test_other_clinic_admin_cannot_give_access(client, setup):
    client.force_login(setup["admin"])
    other = setup["bb"].slot.doctor
    assert client.get(f"/panel/doctors/{other.id}/access/").status_code == 404


def test_prepare_demo_creates_three_jury_accounts(client, db, monkeypatch):
    from django.core.management import call_command
    monkeypatch.setenv("JURY_PASSWORD", "hakam-test-parol-123")
    call_command("prepare_demo", "--owner")
    call_command("prepare_demo", "--owner")                          # qayta ishga tushirish xavfsiz
    for login, expect in [("hakam", "klinika paneli"), ("hakam_shifokor", "shifokor paneli")]:
        client.logout()
        assert client.login(username=login, password="hakam-test-parol-123"), login
        assert expect in client.get("/panel/").content.decode(), login
    assert ClinicStaff.objects.get(user__username="hakam_shifokor").role == ClinicStaff.DOCTOR
    client.logout()
    assert client.login(username="hakam_platforma", password="hakam-test-parol-123")
    assert client.get("/super/").status_code == 200
