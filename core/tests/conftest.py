import os

# Kompyuterdagi .env testlarga ta'sir qilmasin: muzlatish faqat o'z testida yoqiladi
os.environ["GEMINI_FROZEN"] = "0"
os.environ["SCRIBE_STT"] = "gemini"

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from core.models import Clinic, Doctor, Slot, Specialty
from core.services.scheduling import working_times

TZ = ZoneInfo("Asia/Tashkent")
MONDAY = dt.date(2026, 12, 7)  # dushanba
NOW = dt.datetime(2026, 12, 7, 10, 0, tzinfo=TZ)  # dushanba 10:00


@pytest.fixture
def now():
    return NOW


@pytest.fixture
def clinic(db):
    """Terapevt (1 shifokor) va kardiolog; dushanba–chorshanba slotlari."""
    cl = Clinic.objects.create(name="Test klinika", slug="test", address="Test manzil")
    ter = Specialty.objects.create(clinic=cl, name="Terapevt", required_docs="- Pasport")
    kar = Specialty.objects.create(clinic=cl, name="Kardiolog", required_docs="- Pasport\n- EKG")
    d1 = Doctor.objects.create(full_name="Dr. Test Terapevt", specialty=ter)
    d2 = Doctor.objects.create(full_name="Dr. Test Kardiolog", specialty=kar)
    for i in range(3):
        day = MONDAY + dt.timedelta(days=i)
        for t in working_times():
            Slot.objects.create(doctor=d1, date=day, start_time=t)
            Slot.objects.create(doctor=d2, date=day, start_time=t)
    return {"ter": ter, "kar": kar, "d1": d1, "d2": d2, "clinic": cl}


def slot_at(doctor, date, hhmm):
    h, m = map(int, hhmm.split(":"))
    return Slot.objects.get(doctor=doctor, date=date, start_time=dt.time(h, m))
