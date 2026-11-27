"""Jadval mantig'i: bo'sh vaqt qidirish, band qilish, telefon tekshiruvi.

Sof Python + Django ORM. LLM bu yerda ishtirok etmaydi.
"""
import datetime as dt
import re

from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import Booking, Doctor, Slot

MAX_HORIZON_DAYS = 60
SCHEDULE_DAYS_AHEAD = 14  # jadval kamida shuncha kun oldinga tuzilgan bo'ladi
BOOKING_HORIZON_DAYS = 60  # bundan uzoq sanaga yozilmaydi


class PhoneError(ValueError):
    pass


def _min(t):
    return t.hour * 60 + t.minute


def _overlaps(a_start, a_end, b_start, b_end):
    return a_start < b_end and b_start < a_end


def doctor_times(doctor):
    """Shifokorning bir ish kunidagi qabul boshlanish vaqtlari (davomiylik, ish soati, tushlik bo'yicha)."""
    step = doctor.slot_minutes
    if step <= 0:
        return []
    start, end = _min(doctor.work_start), _min(doctor.work_end)
    lunch = None
    if doctor.lunch_start and doctor.lunch_end and doctor.lunch_start < doctor.lunch_end:
        lunch = (_min(doctor.lunch_start), _min(doctor.lunch_end))
    times, cur = [], start
    while cur + step <= end:
        if lunch and _overlaps(cur, cur + step, *lunch):
            cur = max(cur, lunch[1])  # tushlikdan keyin davom etamiz
            continue
        times.append(dt.time(cur // 60, cur % 60))
        cur += step
    return times


def working_times():
    """Standart jadval (09:00–17:00, 13–14 tushlik, 30 daqiqa) — demo va testlar uchun."""
    return doctor_times(Doctor())


def slot_is_valid(slot):
    """Slot shifokorning hozirgi ish kuni va ish soatlari ichidami."""
    d = slot.doctor
    if not d.active or slot.date.weekday() not in d.workdays:
        return False
    s, e = _min(slot.start_time), _min(slot.start_time) + slot.duration_minutes
    if s < _min(d.work_start) or e > _min(d.work_end):
        return False
    if d.lunch_start and d.lunch_end and _overlaps(s, e, _min(d.lunch_start), _min(d.lunch_end)):
        return False
    return True


def specialty_works_on(specialty_id, date):
    """Shu kuni mutaxassislikning kamida bitta faol shifokori ishlaydimi."""
    return any(date.weekday() in d.workdays for d in Doctor.objects.filter(specialty_id=specialty_id, active=True))


def specialty_hours_contain(specialty_id, time):
    m = _min(time)
    return any(
        _min(d.work_start) <= m < _min(d.work_end)
        for d in Doctor.objects.filter(specialty_id=specialty_id, active=True)
    )


@transaction.atomic
def generate_slots(doctor, start_date=None, days=SCHEDULE_DAYS_AHEAD):
    """Shifokor jadvali bo'yicha slotlarni tuzadi/yangilaydi.

    Band qilingan slotlarga tegilmaydi; yangi slotlar band vaqt bilan kesishmaydi.
    Bo'sh eski slotlar o'chiriladi (tarixi bo'lsa 'off' qilinadi). Qaytaradi: {"created", "removed"}.
    """
    start_date = start_date or timezone.localdate()
    grid = doctor_times(doctor) if doctor.active else []
    step = doctor.slot_minutes
    created = removed = 0
    for i in range(days):
        day = start_date + dt.timedelta(days=i)
        day_slots = list(Slot.objects.filter(doctor=doctor, date=day))
        booked = [(_min(s.start_time), _min(s.start_time) + s.duration_minutes)
                  for s in day_slots if s.status == Slot.BOOKED]
        desired = []
        if day.weekday() in doctor.workdays:
            desired = [t for t in grid if not any(_overlaps(_min(t), _min(t) + step, *b) for b in booked)]
        desired_set = set(desired)
        by_time = {}
        for s in day_slots:
            if s.status == Slot.BOOKED:
                continue
            if s.start_time in desired_set:
                by_time[s.start_time] = s
                changed = s.duration_minutes != step or s.status == Slot.OFF
                if changed:
                    s.duration_minutes = step
                    if s.status == Slot.OFF:
                        s.status = Slot.FREE
                    s.save(update_fields=["duration_minutes", "status"])
            elif s.status != Slot.OFF:
                if s.bookings.exists():  # bekor qilingan yozuv tarixi saqlansin
                    s.status = Slot.OFF
                    s.save(update_fields=["status"])
                else:
                    s.delete()
                removed += 1
        new = [Slot(doctor=doctor, date=day, start_time=t, duration_minutes=step)
               for t in desired if t not in by_time]
        Slot.objects.bulk_create(new)
        created += len(new)
    last = start_date + dt.timedelta(days=days - 1)
    if days > 0 and (doctor.schedule_until is None or last > doctor.schedule_until):
        doctor.schedule_until = last
        Doctor.objects.filter(pk=doctor.pk).update(schedule_until=last)
    return {"created": created, "removed": removed}


def rebuild_schedule(doctor, today=None):
    """Sozlama o'zgarganda: bugundan boshlab allaqachon tuzilgan butun davrni qayta tuzadi."""
    today = today or timezone.localdate()
    until = max(doctor.schedule_until or today, today + dt.timedelta(days=SCHEDULE_DAYS_AHEAD - 1))
    return generate_slots(doctor, today, (until - today).days + 1)


def ensure_schedule(doctor, until, today=None):
    """Jadval `until` gacha tuzilmagan bo'lsa, yetishmagan kunlarni qo'shadi (kun o'tishi bilan o'zi uzayadi)."""
    today = today or timezone.localdate()
    if not doctor.active or until < today:
        return
    until = min(until, today + dt.timedelta(days=BOOKING_HORIZON_DAYS))
    start = today if doctor.schedule_until is None or doctor.schedule_until < today         else doctor.schedule_until + dt.timedelta(days=1)
    if start <= until:
        generate_slots(doctor, start, (until - start).days + 1)


def ensure_specialty_schedule(specialty_id, until, today=None):
    for d in Doctor.objects.filter(specialty_id=specialty_id, active=True):
        ensure_schedule(d, until, today)


def is_too_far(date, now=None):
    return date > local_now(now).date() + dt.timedelta(days=BOOKING_HORIZON_DAYS)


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
        "duration_min": slot.duration_minutes,
    }


def find_free_slots(specialty_id, date, doctor_id=None, now=None):
    """Berilgan kundagi bo'sh (kelajakdagi, ish vaqtidagi) slotlar."""
    now = local_now(now)
    if date < now.date() or is_too_far(date, now):
        return []
    ensure_specialty_schedule(specialty_id, max(date, now.date() + dt.timedelta(days=SCHEDULE_DAYS_AHEAD - 1)),
                              today=now.date())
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
        if slot_is_valid(s) and _is_future(s.date, s.start_time, now)
    ]


def find_next_free_days(specialty_id, from_date, limit=5, now=None):
    """from_date dan boshlab bo'sh joyi bor eng yaqin kunlar."""
    now = local_now(now)
    start = max(from_date, now.date())
    result = []
    last = now.date() + dt.timedelta(days=BOOKING_HORIZON_DAYS)
    for i in range(MAX_HORIZON_DAYS):
        day = start + dt.timedelta(days=i)
        if day > last:
            break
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
    if not slot_is_valid(slot):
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
        "duration_min": slot.duration_minutes,
        "patient_name": patient_name,
        "phone": phone,
    }


def cancel_booking(booking_id=None, phone=None, now=None, clinic=None):
    """Qabulni bekor qiladi va slotni bo'shatadi (booking_id yoki telefon bo'yicha; klinika ichida)."""
    now = local_now(now)
    qs = Booking.objects.select_related("slot").filter(status=Booking.ACTIVE)
    if clinic is not None:
        qs = qs.filter(slot__doctor__specialty__clinic=clinic)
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
