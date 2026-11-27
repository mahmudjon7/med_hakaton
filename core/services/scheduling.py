"""Jadval mantig'i: bo'sh vaqt qidirish, band qilish, telefon tekshiruvi.

Sof Python + Django ORM. LLM bu yerda ishtirok etmaydi.
"""
import datetime as dt
import re

from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import Booking, Doctor, Slot

WORKDAYS = {0, 1, 2, 3, 4, 5}  # dushanba–shanba
DAY_START = dt.time(9, 0)
DAY_END = dt.time(17, 0)
LUNCH_START = dt.time(13, 0)
LUNCH_END = dt.time(14, 0)
SLOT_MINUTES = 30
MAX_HORIZON_DAYS = 60


class PhoneError(ValueError):
    pass


def working_times():
    """Bir ish kunidagi barcha slot boshlanish vaqtlari."""
    times = []
    cur = dt.datetime.combine(dt.date(2000, 1, 1), DAY_START)
    end = dt.datetime.combine(dt.date(2000, 1, 1), DAY_END)
    while cur < end:
        t = cur.time()
        if not (LUNCH_START <= t < LUNCH_END):
            times.append(t)
        cur += dt.timedelta(minutes=SLOT_MINUTES)
    return times


WORKING_TIMES = set(working_times())


def is_working_slot(date, time):
    return date.weekday() in WORKDAYS and time in WORKING_TIMES


def local_now(now=None):
    return timezone.localtime(now) if now else timezone.localtime()


def _is_future(date, time, now):
    return dt.datetime.combine(date, time) > now.replace(tzinfo=None)


def normalize_phone(raw):
    """O'zbekiston mobil raqamini +998XXXXXXXXX ko'rinishiga keltiradi."""
    if not isinstance(raw, str):
        raise PhoneError("Telefon raqami matn bo'lishi kerak")
    digits = re.sub(r"[\s\-()+.]", "", raw.strip())
    if not digits.isdigit():
        raise PhoneError("Telefon raqamida faqat raqamlar bo'lishi kerak")
    if len(digits) == 9:
        digits = "998" + digits
    elif len(digits) == 10 and digits.startswith("8"):  # eski 8-9X format
        digits = "998" + digits[1:]
    if len(digits) != 12 or not digits.startswith("998"):
        raise PhoneError("Telefon raqami noto'g'ri. Namuna: +998 90 123 45 67")
    return "+" + digits


def mask_phone(phone):
    """Loglar uchun: +998 90 *** ** 12."""
    if not phone or len(phone) < 13:
        return "***"
    return f"{phone[:4]} {phone[4:6]} *** ** {phone[-2:]}"


def _slot_dict(slot):
    return {
        "slot_id": slot.id,
        "doctor": slot.doctor.full_name,
        "doctor_id": slot.doctor_id,
        "date": slot.date.isoformat(),
        "time": slot.start_time.strftime("%H:%M"),
    }


def find_free_slots(specialty_id, date, doctor_id=None, now=None):
    """Berilgan kundagi bo'sh (kelajakdagi, ish vaqtidagi) slotlar."""
    now = local_now(now)
    if date < now.date() or date.weekday() not in WORKDAYS:
        return []
    qs = (
        Slot.objects.filter(
            date=date,
            status=Slot.FREE,
            doctor__specialty_id=specialty_id,
            doctor__active=True,
        )
        .select_related("doctor")
        .order_by("start_time", "doctor__full_name")
    )
    if doctor_id is not None:
        qs = qs.filter(doctor_id=doctor_id)
    return [
        _slot_dict(s)
        for s in qs
        if s.start_time in WORKING_TIMES and _is_future(s.date, s.start_time, now)
    ]


def find_next_free_days(specialty_id, from_date, limit=5, now=None):
    """from_date dan boshlab bo'sh joyi bor eng yaqin kunlar."""
    now = local_now(now)
    start = max(from_date, now.date())
    result = []
    for i in range(MAX_HORIZON_DAYS):
        day = start + dt.timedelta(days=i)
        free = find_free_slots(specialty_id, day, now=now)
        if free:
            result.append({"date": day.isoformat(), "free_count": len(free)})
            if len(result) >= limit:
                break
    return result


def nearest_slots(slots, time, limit=3):
    """Berilgan vaqtga eng yaqin bo'sh slotlar."""
    target = time.hour * 60 + time.minute

    def dist(s):
        h, m = map(int, s["time"].split(":"))
        return abs(h * 60 + m - target)

    return sorted(slots, key=dist)[:limit]


def book_slot(slot_id, patient_name, phone, channel="web", now=None):
    """Slotni atomik band qiladi. Ikki kishi bir slotga yozila olmaydi."""
    now = local_now(now)
    patient_name = (patient_name or "").strip()
    if not patient_name or len(patient_name) > 150:
        return {"ok": False, "error": "invalid_name"}
    try:
        phone = normalize_phone(phone)
    except PhoneError:
        return {"ok": False, "error": "invalid_phone"}
    if channel not in dict(Booking.CHANNEL_CHOICES):
        return {"ok": False, "error": "invalid_channel"}

    slot = Slot.objects.select_related("doctor__specialty").filter(id=slot_id).first()
    if slot is None:
        return {"ok": False, "error": "slot_not_found"}
    if not slot.doctor.active or not is_working_slot(slot.date, slot.start_time):
        return {"ok": False, "error": "outside_working_hours"}
    if not _is_future(slot.date, slot.start_time, now):
        return {"ok": False, "error": "slot_in_past"}

    try:
        with transaction.atomic():
            updated = Slot.objects.filter(id=slot.id, status=Slot.FREE).update(status=Slot.BOOKED)
            if updated != 1:
                return {"ok": False, "error": "slot_taken"}
            booking = Booking.objects.create(
                slot=slot, patient_name=patient_name, phone=phone, channel=channel
            )
    except IntegrityError:
        return {"ok": False, "error": "slot_taken"}

    return {
        "ok": True,
        "booking_id": booking.id,
        "doctor": slot.doctor.full_name,
        "specialty": slot.doctor.specialty.name,
        "date": slot.date.isoformat(),
        "time": slot.start_time.strftime("%H:%M"),
        "patient_name": patient_name,
        "phone": phone,
    }


def cancel_booking(booking_id=None, phone=None, now=None):
    """Qabulni bekor qiladi va slotni bo'shatadi (booking_id yoki telefon bo'yicha)."""
    now = local_now(now)
    qs = Booking.objects.select_related("slot").filter(status=Booking.ACTIVE)
    if booking_id is not None:
        qs = qs.filter(id=booking_id)
    elif phone:
        try:
            qs = qs.filter(phone=normalize_phone(phone))
        except PhoneError:
            return {"ok": False, "error": "invalid_phone"}
    else:
        return {"ok": False, "error": "missing_argument"}

    future = [b for b in qs.order_by("slot__date", "slot__start_time")
              if _is_future(b.slot.date, b.slot.start_time, now)]
    if not future:
        return {"ok": False, "error": "booking_not_found"}
    booking = future[0]
    with transaction.atomic():
        booking.status = Booking.CANCELLED
        booking.save(update_fields=["status"])
        # Bekor qilingan yozuv tarixda qoladi, slot yangi Booking uchun ochiladi.
        Slot.objects.filter(id=booking.slot_id).update(status=Slot.FREE)
    return {"ok": True, "booking_id": booking.id}


def active_doctors(specialty_id):
    return list(Doctor.objects.filter(specialty_id=specialty_id, active=True))
