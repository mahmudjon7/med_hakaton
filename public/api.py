"""Ochiq API — bemorlar sayti uchun backend ma'lumotlari (JSON).

Faqat bemorga kerakli ma'lumot chiqadi: klinika, mutaxassislik, shifokor, bo'sh vaqt.
Boshqa bemorlarning ismi/telefoni hech qachon chiqmaydi. Yozilish mantig'i scheduling.book_slot da (atomik).
"""
import datetime as dt
import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from core.models import Booking, Clinic, Doctor, Slot, Specialty
from core.services import scheduling
from core.services.tools import WEEKDAYS_UZ

log = logging.getLogger(__name__)

DAYS_AHEAD = 14
MAX_ACTIVE_PER_PHONE = 3      # bitta telefon bir klinikada nechta kelgusi qabulga ega bo'la oladi
BOOKINGS_PER_IP_HOUR = 10     # bot/spamdan himoya

ERRORS = {
    "slot_taken": "Bu vaqtni hozirgina boshqa bemor band qildi. Iltimos, boshqa vaqt tanlang.",
    "slot_not_found": "Vaqt topilmadi. Sahifani yangilab, qayta tanlang.",
    "slot_in_past": "Bu vaqt o'tib ketgan. Boshqa vaqt tanlang.",
    "outside_working_hours": "Bu vaqtda shifokor qabul qilmaydi.",
    "invalid_name": "Ismingizni yozing.",
    "invalid_phone": "Telefon raqami noto'g'ri. Namuna: +998 90 123 45 67",
    "too_many": "Bu telefon raqamiga allaqachon bir nechta qabul yozilgan. Ortiqcha bo'lsa, klinikaga qo'ng'iroq qiling.",
    "rate_limited": "Juda ko'p urinish. Birozdan keyin qayta urinib ko'ring.",
    "service_stopped": "Bu klinikada onlayn yozilish vaqtincha to'xtatilgan.",
    "bad_request": "So'rov noto'g'ri.",
}


def _err(code, status=400):
    return JsonResponse({"ok": False, "error": code, "message": ERRORS.get(code, ERRORS["bad_request"])}, status=status)


def public_clinics():
    """Saytda ko'rinadigan klinikalar: faol, obunasi o'tmagan, kamida bitta faol shifokori bor."""
    items = (Clinic.objects.filter(active=True)
             .annotate(doctors_n=Count("specialties__doctors", filter=Q(specialties__doctors__active=True), distinct=True))
             .filter(doctors_n__gt=0).order_by("name"))
    return [c for c in items if c.service_ok]


def clinic_dict(c):
    return {
        "slug": c.slug, "name": c.name, "address": c.address, "phone": c.phone,
        "telegram": f"https://t.me/{c.telegram_bot_username}" if c.telegram_bot_username else None,
        "service_ok": c.service_ok,
    }


def clinic_catalog(clinic):
    specs = (Specialty.objects.filter(clinic=clinic, doctors__active=True).distinct()
             .prefetch_related("doctors").order_by("name"))
    return [{
        "id": s.id, "name": s.name, "docs": s.required_docs,
        "doctors": [{"id": d.id, "name": d.full_name, "slot_minutes": d.slot_minutes,
                     "work": f"{d.work_start:%H:%M}–{d.work_end:%H:%M}", "days": d.workdays_display}
                    for d in s.doctors.all() if d.active],
    } for s in specs]


def _clinic(slug):
    return get_object_or_404(Clinic, slug=slug)


def _doctor(clinic, request):
    did = request.GET.get("doctor", "")
    if not did.isdigit():
        return None
    return Doctor.objects.select_related("specialty").filter(
        id=int(did), active=True, specialty__clinic=clinic).first()


@require_GET
@ensure_csrf_cookie
def api_csrf(request):
    """SPA (React) uchun: csrftoken cookie'sini o'rnatadi. Keyin POST da X-CSRFToken sarlavhasi bilan yuboriladi."""
    return JsonResponse({"ok": True})


@require_GET
def api_clinics(request):
    return JsonResponse({"clinics": [{**clinic_dict(c), "doctors": c.doctors_n} for c in public_clinics()]})


@require_GET
def api_clinic(request, slug):
    clinic = _clinic(slug)
    return JsonResponse({"clinic": clinic_dict(clinic), "specialties": clinic_catalog(clinic) if clinic.service_ok else []})


@require_GET
def api_days(request, slug):
    """Shifokorning keyingi 14 kuni: har kunda nechta bo'sh vaqt bor."""
    clinic = _clinic(slug)
    doctor = _doctor(clinic, request)
    if doctor is None or not clinic.service_ok:
        return _err("slot_not_found", 404)
    now = scheduling.local_now()
    days = []
    for i in range(DAYS_AHEAD):
        d = now.date() + dt.timedelta(days=i)
        works = d.weekday() in doctor.workdays
        free = len(scheduling.find_free_slots(doctor.specialty_id, d, doctor_id=doctor.id, now=now)) if works else 0
        days.append({"date": d.isoformat(), "day": d.day, "weekday": WEEKDAYS_UZ[d.weekday()],
                     "works": works, "free": free})
    return JsonResponse({"doctor": doctor.full_name, "days": days})


@require_GET
def api_slots(request, slug):
    clinic = _clinic(slug)
    doctor = _doctor(clinic, request)
    try:
        date = dt.date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return _err("bad_request")
    if doctor is None or not clinic.service_ok:
        return _err("slot_not_found", 404)
    slots = scheduling.find_free_slots(doctor.specialty_id, date, doctor_id=doctor.id)
    return JsonResponse({"date": date.isoformat(), "weekday": WEEKDAYS_UZ[date.weekday()], "slots": [
        {"slot_id": s["slot_id"], "time": s["time"], "minutes": s["duration_min"]} for s in slots]})


def _limited(key, limit, seconds):
    k = f"rl:pub:{key}"
    cache.add(k, 0, timeout=seconds)
    try:
        return cache.incr(k) > limit
    except ValueError:
        cache.set(k, 1, timeout=seconds)
        return False


@require_POST
def api_book(request, slug):
    """Saytdan yozilish. CSRF himoyasi yoqilgan (sahifa cookie beradi, JS X-CSRFToken yuboradi)."""
    clinic = _clinic(slug)
    if not clinic.service_ok:
        return _err("service_stopped", 403)
    try:
        body = json.loads(request.body or b"{}")
        slot_id = int(body.get("slot_id"))
    except (ValueError, TypeError, json.JSONDecodeError):
        return _err("bad_request")
    name = str(body.get("name") or "").strip()[:150]
    try:
        phone = scheduling.normalize_phone(str(body.get("phone") or ""))
    except scheduling.PhoneError:
        return _err("invalid_phone")
    if len(name) < 2:
        return _err("invalid_name")

    if _limited(f"ip:{request.META.get('REMOTE_ADDR', '?')}", BOOKINGS_PER_IP_HOUR, 3600):
        return _err("rate_limited", 429)

    slot = Slot.objects.select_related("doctor__specialty").filter(
        id=slot_id, doctor__specialty__clinic=clinic).first()
    if slot is None:
        return _err("slot_not_found", 404)
    active = Booking.objects.filter(
        phone=phone, status=Booking.ACTIVE, slot__doctor__specialty__clinic=clinic,
        slot__date__gte=timezone.localdate()).count()
    if active >= MAX_ACTIVE_PER_PHONE:
        return _err("too_many", 409)

    r = scheduling.book_slot(slot.id, name, phone, channel="site")
    if not r["ok"]:
        return _err(r["error"], 409 if r["error"] == "slot_taken" else 400)
    log.info("Sayt orqali qabul #%s (%s) %s", r["booking_id"], clinic.slug, scheduling.mask_phone(phone))
    return JsonResponse({"ok": True, "booking": {
        "id": r["booking_id"], "doctor": r["doctor"], "specialty": r["specialty"],
        "date": r["date"], "weekday": WEEKDAYS_UZ[dt.date.fromisoformat(r["date"]).weekday()],
        "time": r["time"], "minutes": r["duration_min"],
        "address": clinic.address or settings.CLINIC_ADDRESS, "phone": clinic.phone,
        "docs": slot.doctor.specialty.required_docs,
    }})
