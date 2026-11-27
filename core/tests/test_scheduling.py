import datetime as dt
import threading

import pytest
from django.db import connection

from core.models import Booking, Slot
from core.services import scheduling as s
from core.tests.conftest import MONDAY, slot_at

TUESDAY = MONDAY + dt.timedelta(days=1)
WEDNESDAY = MONDAY + dt.timedelta(days=2)
SUNDAY = MONDAY + dt.timedelta(days=6)


# --- bo'sh vaqt qidirish ---

def test_working_times_skip_lunch():
    times = s.working_times()
    assert len(times) == 14
    assert dt.time(9, 0) in times and dt.time(16, 30) in times
    assert dt.time(13, 0) not in times and dt.time(13, 30) not in times
    assert dt.time(17, 0) not in times


def test_free_day_returns_all_slots(clinic, now):
    slots = s.find_free_slots(clinic["ter"].id, TUESDAY, now=now)
    assert len(slots) == 14
    assert slots[0]["time"] == "09:00"
    assert all(x["doctor"] == "Dr. Test Terapevt" for x in slots)


def test_today_excludes_past_times(clinic, now):
    slots = s.find_free_slots(clinic["ter"].id, MONDAY, now=now)
    assert [x["time"] for x in slots][0] == "10:30"  # 10:00 va undan oldingilar o'tgan


def test_partially_booked_day(clinic, now):
    for hhmm in ("09:00", "09:30", "14:00"):
        slot = slot_at(clinic["d1"], TUESDAY, hhmm)
        slot.status = Slot.BOOKED
        slot.save()
    times = [x["time"] for x in s.find_free_slots(clinic["ter"].id, TUESDAY, now=now)]
    assert len(times) == 11
    assert "09:00" not in times and "14:00" not in times


def test_fully_booked_day_and_next_free_days(clinic, now):
    Slot.objects.filter(doctor=clinic["d1"], date=TUESDAY).update(status=Slot.BOOKED)
    assert s.find_free_slots(clinic["ter"].id, TUESDAY, now=now) == []
    days = s.find_next_free_days(clinic["ter"].id, TUESDAY, now=now)
    assert days[0] == {"date": WEDNESDAY.isoformat(), "free_count": 14}


def test_past_date_returns_nothing(clinic, now):
    assert s.find_free_slots(clinic["ter"].id, MONDAY - dt.timedelta(days=1), now=now) == []


def test_sunday_returns_nothing(clinic, now):
    Slot.objects.create(doctor=clinic["d1"], date=SUNDAY, start_time=dt.time(10, 0))
    assert s.find_free_slots(clinic["ter"].id, SUNDAY, now=now) == []


def test_out_of_hours_slot_is_ignored(clinic, now):
    Slot.objects.create(doctor=clinic["d1"], date=TUESDAY, start_time=dt.time(20, 0))
    Slot.objects.create(doctor=clinic["d1"], date=TUESDAY, start_time=dt.time(13, 0))
    times = [x["time"] for x in s.find_free_slots(clinic["ter"].id, TUESDAY, now=now)]
    assert "20:00" not in times and "13:00" not in times


def test_inactive_doctor_hidden(clinic, now):
    clinic["d1"].active = False
    clinic["d1"].save()
    assert s.find_free_slots(clinic["ter"].id, TUESDAY, now=now) == []


def test_nearest_slots():
    slots = [{"time": t} for t in ("09:00", "11:00", "11:30", "15:00")]
    assert [x["time"] for x in s.nearest_slots(slots, dt.time(11, 15), limit=2)] == ["11:00", "11:30"]


# --- band qilish ---

def test_book_slot_success(clinic, now):
    slot = slot_at(clinic["d1"], TUESDAY, "10:00")
    r = s.book_slot(slot.id, "Test Bemor", "90 123 45 67", "telegram", now=now)
    assert r["ok"] is True and r["phone"] == "+998901234567"
    slot.refresh_from_db()
    assert slot.status == Slot.BOOKED
    assert Booking.objects.get(id=r["booking_id"]).channel == "telegram"


def test_double_booking_sequential(clinic, now):
    slot = slot_at(clinic["d1"], TUESDAY, "10:00")
    assert s.book_slot(slot.id, "Birinchi", "+998901234567", now=now)["ok"]
    r = s.book_slot(slot.id, "Ikkinchi", "+998907654321", now=now)
    assert r == {"ok": False, "error": "slot_taken"}
    assert Booking.objects.filter(slot=slot).count() == 1


@pytest.mark.django_db(transaction=True)
def test_double_booking_concurrent(clinic, now):
    """Bir vaqtda 8 ta oqim bitta slotni band qilishga urinadi — faqat bittasi muvaffaqiyatli."""
    slot = slot_at(clinic["d1"], TUESDAY, "11:00")
    barrier = threading.Barrier(8)
    results = []

    def worker(i):
        try:
            barrier.wait()
            results.append(s.book_slot(slot.id, f"Bemor {i}", f"+99890000000{i}", now=now))
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    ok = [r for r in results if r["ok"]]
    assert len(results) == 8
    assert len(ok) == 1
    assert all(r["error"] == "slot_taken" for r in results if not r["ok"])
    assert Booking.objects.filter(slot=slot, status=Booking.ACTIVE).count() == 1


def test_book_past_slot_rejected(clinic, now):
    slot = slot_at(clinic["d1"], MONDAY, "09:30")
    assert s.book_slot(slot.id, "Bemor", "+998901234567", now=now) == {"ok": False, "error": "slot_in_past"}


def test_book_out_of_hours_rejected(clinic, now):
    slot = Slot.objects.create(doctor=clinic["d1"], date=TUESDAY, start_time=dt.time(19, 0))
    assert s.book_slot(slot.id, "Bemor", "+998901234567", now=now)["error"] == "outside_working_hours"


def test_book_invalid_inputs(clinic, now):
    slot = slot_at(clinic["d1"], TUESDAY, "10:00")
    assert s.book_slot(slot.id, "", "+998901234567", now=now)["error"] == "invalid_name"
    assert s.book_slot(slot.id, "Bemor", "123", now=now)["error"] == "invalid_phone"
    assert s.book_slot(999999, "Bemor", "+998901234567", now=now)["error"] == "slot_not_found"
    slot.refresh_from_db()
    assert slot.status == Slot.FREE


def test_cancel_and_rebook(clinic, now):
    slot = slot_at(clinic["d1"], TUESDAY, "10:00")
    first = s.book_slot(slot.id, "Bemor", "+998901234567", now=now)
    assert s.cancel_booking(phone="90 123 45 67", now=now) == {"ok": True, "booking_id": first["booking_id"]}
    second = s.book_slot(slot.id, "Boshqa", "+998907654321", now=now)
    assert second["ok"]
    assert s.cancel_booking(booking_id=999, now=now)["error"] == "booking_not_found"


# --- telefon ---

@pytest.mark.parametrize("raw", [
    "90 123 45 67", "+998901234567", "998-90-123-45-67", "998901234567",
    "901234567", "+998 (90) 123-45-67", "8 90 123 45 67",
])
def test_phone_normalization_ok(raw):
    assert s.normalize_phone(raw) == "+998901234567"


@pytest.mark.parametrize("raw", ["", "12345", "+7 912 345 67 89", "90 123 45 6a", "+9989012345678", None, 901234567])
def test_phone_normalization_bad(raw):
    with pytest.raises(s.PhoneError):
        s.normalize_phone(raw)


def test_mask_phone():
    assert s.mask_phone("+998901234512") == "+998 90 *** ** 12"


# --- shifokor jadvali (panel) ---

def _times(doctor, date):
    return [x.start_time.strftime("%H:%M") for x in Slot.objects.filter(doctor=doctor, date=date).exclude(status="off").order_by("start_time")]


def test_doctor_times_20_minutes():
    from core.models import Doctor
    d = Doctor(slot_minutes=20)  # 09-17, tushlik 13-14
    times = [t.strftime("%H:%M") for t in s.doctor_times(d)]
    assert times[:4] == ["09:00", "09:20", "09:40", "10:00"]
    assert "12:40" in times and "13:00" not in times and "14:00" in times
    assert times[-1] == "16:40" and len(times) == 21


def test_doctor_times_lunch_alignment_and_no_lunch():
    from core.models import Doctor
    d = Doctor(slot_minutes=40)
    times = [t.strftime("%H:%M") for t in s.doctor_times(d)]
    assert "12:20" in times and "13:00" not in times and times[times.index("12:20") + 1] == "14:00"
    assert times[-1] == "16:00"  # 16:00+40 = 16:40; 16:40+40 > 17:00
    d2 = Doctor(slot_minutes=60, lunch_start=None, lunch_end=None, work_start=dt.time(8), work_end=dt.time(12))
    assert [t.hour for t in s.doctor_times(d2)] == [8, 9, 10, 11]


def test_generate_slots_respects_workdays(clinic, now):
    d = clinic["d1"]
    d.work_days = "0,2"  # faqat dushanba va chorshanba
    d.save()
    s.generate_slots(d, MONDAY, 7)
    assert _times(d, TUESDAY) == []
    assert len(_times(d, WEDNESDAY)) == 14
    assert Slot.objects.filter(doctor=d, date=SUNDAY).count() == 0


def test_change_duration_keeps_bookings_and_avoids_overlap(clinic, now):
    d = clinic["d1"]
    booked = slot_at(d, TUESDAY, "10:00")
    r = s.book_slot(booked.id, "Bemor", "+998901234567", now=now)
    assert r["ok"]
    d.slot_minutes = 20
    d.save()
    s.generate_slots(d, TUESDAY, 1)
    times = _times(d, TUESDAY)
    assert "10:00" in times  # band slot joyida
    booked.refresh_from_db()
    assert booked.status == "booked" and booked.duration_minutes == 30
    assert "10:20" not in times  # 10:00–10:30 band bilan kesishadi
    assert "09:40" in times and "10:40" in times
    free = Slot.objects.filter(doctor=d, date=TUESDAY, status="free")
    assert all(x.duration_minutes == 20 for x in free)


def test_regenerate_is_idempotent_and_keeps_cancelled_history(clinic, now):
    d = clinic["d1"]
    slot = slot_at(d, TUESDAY, "09:30")
    first = s.book_slot(slot.id, "Bemor", "+998901234567", now=now)
    s.cancel_booking(booking_id=first["booking_id"], now=now)
    d.slot_minutes = 40
    d.save()
    s.generate_slots(d, TUESDAY, 1)
    slot.refresh_from_db()
    assert slot.status == "off"  # 09:30 yangi jadvalda yo'q, lekin tarix o'chmadi
    before = _times(d, TUESDAY)
    assert s.generate_slots(d, TUESDAY, 1) == {"created": 0, "removed": 0}
    assert _times(d, TUESDAY) == before
    d.slot_minutes = 30
    d.save()
    s.generate_slots(d, TUESDAY, 1)
    slot.refresh_from_db()
    assert slot.status == "free"  # eski vaqt qayta jadvalga kirdi


def test_blocked_slot_is_not_offered(clinic, now):
    slot = slot_at(clinic["d1"], TUESDAY, "10:00")
    slot.status = "blocked"
    slot.save()
    times = [x["time"] for x in s.find_free_slots(clinic["ter"].id, TUESDAY, now=now)]
    assert "10:00" not in times
    assert s.book_slot(slot.id, "B", "+998901234567", now=now)["error"] == "slot_taken"


def test_slot_outside_new_hours_not_bookable(clinic, now):
    d = clinic["d1"]
    slot = slot_at(d, TUESDAY, "16:30")
    d.work_end = dt.time(16, 0)
    d.save()
    assert s.book_slot(slot.id, "B", "+998901234567", now=now)["error"] == "outside_working_hours"
    assert "16:30" not in [x["time"] for x in s.find_free_slots(clinic["ter"].id, TUESDAY, now=now)]


def test_schedule_extends_itself(clinic, now):
    """Jadval qo'lda tuzilmagan uzoq kun so'ralsa, o'zi tuziladi (kun o'tishi bilan uzayadi)."""
    far = MONDAY + dt.timedelta(days=30)  # dushanba, 2027-01-06 atrofida
    while far.weekday() == 6:
        far += dt.timedelta(days=1)
    assert not Slot.objects.filter(date=far).exists()
    slots = s.find_free_slots(clinic["ter"].id, far, now=now)
    assert len(slots) == 14
    clinic["d1"].refresh_from_db()
    assert clinic["d1"].schedule_until >= far
    # ikkinchi marta — yangi slot qo'shilmaydi
    before = Slot.objects.count()
    s.find_free_slots(clinic["ter"].id, far, now=now)
    assert Slot.objects.count() == before


def test_next_free_days_beyond_14_days(clinic, now):
    Slot.objects.filter(doctor=clinic["d1"]).update(status="booked")  # mavjud 3 kun to'liq band
    days = s.find_next_free_days(clinic["ter"].id, MONDAY, now=now)
    assert days and days[0]["date"] == (MONDAY + dt.timedelta(days=3)).isoformat()


def test_too_far_returns_nothing(clinic, now):
    assert s.find_free_slots(clinic["ter"].id, MONDAY + dt.timedelta(days=61), now=now) == []
