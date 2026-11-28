"""Klinika paneli: qabullar, shifokorlar va ularning jadvali, mutaxassisliklar.

Har so'rov bitta klinikaga bog'langan (request.clinic): klinika admini faqat o'z klinikasini ko'radi,
platforma egasi (superuser) esa /super/ dan tanlangan klinikaga "kiradi".
"""
import datetime as dt
from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.db.models import Count, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.exports import bookings_csv_response, notes_xlsx_response
from core.models import WEEKDAY_CHOICES, Booking, Clinic, Doctor, Slot, Specialty, VisitNote
from core.services.llm import LLMError
from core.services import scheduling

from .forms import DoctorForm, SpecialtyForm

WEEKDAYS = dict(WEEKDAY_CHOICES)
SESSION_CLINIC = "super_clinic_id"


def get_user_clinic(request):
    """Foydalanuvchi hozir ishlayotgan klinika yoki None."""
    user = request.user
    if not user.is_authenticated or not user.is_active:
        return None
    staff = getattr(user, "clinic_staff", None)
    if staff is not None:
        return staff.clinic
    if user.is_superuser:
        cid = request.session.get(SESSION_CLINIC)
        return Clinic.objects.filter(id=cid).first() if cid else None
    return None


def admin_entry(request, rest=""):
    """/admin — web admin panelga kirish: platforma egasi Super panelga, klinika xodimi klinika paneliga."""
    user = request.user
    if user.is_authenticated and user.is_superuser and not hasattr(user, "clinic_staff"):
        return redirect("super:clinics")
    return redirect("panel:dashboard")  # kirmagan bo'lsa — panel login sahifasiga o'tadi


def clinic_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse("panel:login"))
        clinic = get_user_clinic(request)
        if clinic is None:
            if request.user.is_superuser:
                return redirect("super:clinics")
            messages.error(request, "Sizning akkauntingiz hech qaysi klinikaga biriktirilmagan.")
            return redirect("panel:login")
        request.clinic = clinic
        return view(request, *args, **kwargs)
    return wrapper


# --- klinika bo'yicha filtrlangan querysetlar ---

def _doctors(request):
    return Doctor.objects.filter(specialty__clinic=request.clinic)


def _bookings(request):
    return Booking.objects.filter(slot__doctor__specialty__clinic=request.clinic)


def _slots(request):
    return Slot.objects.filter(doctor__specialty__clinic=request.clinic)


def _specialties(request):
    return Specialty.objects.filter(clinic=request.clinic)


def _date_param(request, key="date"):
    try:
        return dt.date.fromisoformat(request.GET.get(key, ""))
    except ValueError:
        return timezone.localdate()


def _day_label(d):
    return f"{d.strftime('%d.%m.%Y')}, {WEEKDAYS[str(d.weekday())].lower()}"


@clinic_required
def dashboard(request):
    day = _date_param(request)
    doctor_id = request.GET.get("doctor") or ""
    bookings = (
        _bookings(request).filter(slot__date=day, status=Booking.ACTIVE)
        .select_related("slot__doctor__specialty", "note")
        .order_by("slot__start_time", "slot__doctor__full_name")
    )
    if doctor_id.isdigit():
        bookings = bookings.filter(slot__doctor_id=int(doctor_id))
    today = timezone.localdate()
    active_doctors = _doctors(request).filter(active=True)
    for d in active_doctors:
        scheduling.ensure_schedule(d, max(day, today + dt.timedelta(days=scheduling.SCHEDULE_DAYS_AHEAD - 1)))
    now = scheduling.local_now()
    free_today = [
        s for s in _slots(request).filter(date=day, status=Slot.FREE).select_related("doctor")
        if scheduling.slot_is_valid(s) and (day > today or (day == today and s.start_time > now.time()))
    ]
    stats = {
        "bookings": bookings.count(),
        "free": len(free_today),
        "created_today": _bookings(request).filter(created_at__date=today).count(),
        "upcoming": _bookings(request).filter(status=Booking.ACTIVE, slot__date__gte=today).count(),
    }
    recent = _bookings(request).select_related("slot__doctor__specialty").order_by("-created_at")[:8]
    return render(request, "panel/dashboard.html", {
        "day": day, "day_label": _day_label(day), "today": today,
        "prev": day - dt.timedelta(days=1), "next": day + dt.timedelta(days=1),
        "bookings": bookings, "stats": stats, "recent": recent,
        "doctors": active_doctors, "doctor_id": doctor_id,
    })


@clinic_required
def live_stamp(request):
    """Panel har necha soniyada so'raydi: qabullar o'zgargan bo'lsa, sahifa yangilanadi."""
    agg = _bookings(request).aggregate(
        last=Max("id"),
        active=Count("id", filter=Q(status=Booking.ACTIVE)),
        cancelled=Count("id", filter=Q(status=Booking.CANCELLED)),
    )
    blocked = _slots(request).filter(status=Slot.BLOCKED).count()
    return JsonResponse({"stamp": f"{agg['last']}:{agg['active']}:{agg['cancelled']}:{blocked}",
                         "last_id": agg["last"] or 0})


@clinic_required
@require_POST
def booking_cancel(request, pk):
    booking = get_object_or_404(_bookings(request), pk=pk, status=Booking.ACTIVE)
    r = scheduling.cancel_booking(booking_id=booking.id, clinic=request.clinic)
    if r["ok"]:
        messages.success(request, f"Qabul bekor qilindi: {booking.patient_name}, {booking.slot.date} "
                                  f"{booking.slot.start_time:%H:%M}. Vaqt yana bo'sh.")
    else:
        messages.error(request, "Bu qabulni bekor qilib bo'lmadi (vaqti o'tib ketgan bo'lishi mumkin).")
    nxt = request.POST.get("next") or ""
    return redirect(nxt if nxt.startswith("/panel/") else "panel:dashboard")


@clinic_required
def export_csv(request):
    start = _date_param(request, "from")
    end = _date_param(request, "to")
    qs = _bookings(request).filter(slot__date__range=(min(start, end), max(start, end)))
    return bookings_csv_response(qs)


# --- shifokorlar ---

@clinic_required
def doctors(request):
    today = timezone.localdate()
    items = (
        _doctors(request).select_related("specialty")
        .annotate(upcoming=Count("slots__bookings", filter=Q(
            slots__bookings__status=Booking.ACTIVE, slots__date__gte=today)))
        .order_by("-active", "specialty__name", "full_name")
    )
    return render(request, "panel/doctors.html", {"doctors": items})


@clinic_required
def doctor_form(request, pk=None):
    doctor = get_object_or_404(_doctors(request), pk=pk) if pk else None
    form = DoctorForm(request.POST or None, instance=doctor, clinic=request.clinic)
    if request.method == "POST" and form.is_valid():
        doctor = form.save()
        r = scheduling.rebuild_schedule(doctor)
        new_spec = getattr(form, "created_specialty", None)
        if new_spec:
            messages.info(request, f"Yangi mutaxassislik qo'shildi: {new_spec.name}. Bemor olib kelishi kerak bo'lgan "
                                   "hujjatlarni «Mutaxassisliklar» bo'limida to'ldirishingiz mumkin.")
        messages.success(request, (
            f"{doctor.full_name} saqlandi. Jadval yangilandi: "
            f"{r['created']} ta yangi vaqt, {r['removed']} ta eski bo'sh vaqt olib tashlandi. "
            "Band qilingan qabullar o'zgarmadi."
        ))
        return redirect("panel:doctor_schedule", pk=doctor.pk)
    return render(request, "panel/doctor_form.html", {"form": form, "doctor": doctor})


@clinic_required
@require_POST
def doctor_delete(request, pk):
    doctor = get_object_or_404(_doctors(request), pk=pk)
    if Booking.objects.filter(slot__doctor=doctor).exists():
        upcoming = Booking.objects.filter(
            slot__doctor=doctor, status=Booking.ACTIVE, slot__date__gte=timezone.localdate()).count()
        doctor.active = False
        doctor.save(update_fields=["active"])
        scheduling.rebuild_schedule(doctor)  # faolsiz: kelajakdagi bo'sh vaqtlar olib tashlanadi
        msg = f"{doctor.full_name} ro'yxatdan olib tashlandi (faolsiz). Qabullar tarixi saqlandi."
        if upcoming:
            msg += f" Diqqat: {upcoming} ta oldindan yozilgan bemor bor — ular bilan bog'laning."
            messages.warning(request, msg)
        else:
            messages.success(request, msg)
    else:
        name = doctor.full_name
        doctor.delete()
        messages.success(request, f"{name} o'chirildi.")
    return redirect("panel:doctors")


@clinic_required
def doctor_schedule(request, pk):
    doctor = get_object_or_404(_doctors(request).select_related("specialty"), pk=pk)
    day = _date_param(request)
    today = timezone.localdate()
    scheduling.ensure_schedule(doctor, max(day, today + dt.timedelta(days=13)))
    slots = list(
        Slot.objects.filter(doctor=doctor, date=day).exclude(status=Slot.OFF)
        .prefetch_related("bookings").order_by("start_time")
    )
    now = scheduling.local_now()
    for s in slots:
        s.active_booking = next((b for b in s.bookings.all() if b.status == Booking.ACTIVE), None)
        s.past = dt.datetime.combine(s.date, s.start_time) <= now.replace(tzinfo=None)
    week = []
    counts = {
        r["date"]: r for r in Slot.objects.filter(doctor=doctor, date__range=(today, today + dt.timedelta(days=13)))
        .values("date").annotate(free=Count("id", filter=Q(status=Slot.FREE)),
                                 booked=Count("id", filter=Q(status=Slot.BOOKED)))
    }
    for i in range(14):
        d = today + dt.timedelta(days=i)
        c = counts.get(d, {})
        week.append({"date": d, "wd": WEEKDAYS[str(d.weekday())][:2], "free": c.get("free", 0),
                     "booked": c.get("booked", 0), "works": d.weekday() in doctor.workdays})
    return render(request, "panel/doctor_schedule.html", {
        "doctor": doctor, "day": day, "day_label": _day_label(day), "slots": slots, "week": week,
        "prev": day - dt.timedelta(days=1), "next": day + dt.timedelta(days=1),
        "works_today": day.weekday() in doctor.workdays,
    })


@clinic_required
@require_POST
def slot_toggle(request, pk):
    slot = get_object_or_404(_slots(request), pk=pk)
    if slot.status == Slot.FREE:
        Slot.objects.filter(pk=pk, status=Slot.FREE).update(status=Slot.BLOCKED)
        messages.info(request, f"{slot.start_time:%H:%M} yopildi — bot bu vaqtni taklif qilmaydi.")
    elif slot.status == Slot.BLOCKED:
        Slot.objects.filter(pk=pk, status=Slot.BLOCKED).update(status=Slot.FREE)
        messages.info(request, f"{slot.start_time:%H:%M} qayta ochildi.")
    url = reverse("panel:doctor_schedule", args=[slot.doctor_id])
    return redirect(f"{url}?date={slot.date.isoformat()}")


@clinic_required
@require_POST
def doctor_regenerate(request, pk):
    doctor = get_object_or_404(_doctors(request), pk=pk)
    r = scheduling.rebuild_schedule(doctor)
    messages.success(request, f"Jadval qayta tuzildi: {r['created']} ta yangi vaqt, {r['removed']} ta olib tashlandi.")
    return redirect("panel:doctor_schedule", pk=pk)


# --- mutaxassisliklar ---

@clinic_required
def specialties(request):
    items = _specialties(request).annotate(n=Count("doctors", filter=Q(doctors__active=True)))
    return render(request, "panel/specialties.html", {"specialties": items})


@clinic_required
def specialty_form(request, pk=None):
    spec = get_object_or_404(_specialties(request), pk=pk) if pk else None
    form = SpecialtyForm(request.POST or None, instance=spec, clinic=request.clinic)
    if request.method == "POST" and form.is_valid():
        spec = form.save()
        messages.success(request, f"{spec.name} saqlandi.")
        return redirect("panel:specialties")
    return render(request, "panel/specialty_form.html", {"form": form, "spec": spec})


@clinic_required
@require_POST
def specialty_delete(request, pk):
    spec = get_object_or_404(_specialties(request), pk=pk)
    if spec.doctors.exists():
        messages.error(request, f"{spec.name} da shifokorlar bor. Avval ularni boshqa mutaxassislikka o'tkazing yoki o'chiring.")
    else:
        spec.delete()
        messages.success(request, f"{spec.name} o'chirildi.")
    return redirect("panel:specialties")


# --- AI-kotib: qabul suhbatidan tibbiy yozuv ---

NOTE_AUDIO_MAX_BYTES = 15 * 1024 * 1024          # ~7 daqiqa WAV (16 kHz mono)
NOTE_AUDIO_TYPES = {"audio/wav", "audio/x-wav", "audio/wave", "audio/ogg", "audio/mpeg", "audio/mp3",
                    "audio/aac", "audio/mp4", "audio/x-m4a", "audio/flac"}


def _scribe_llm():
    from core.views import get_service  # bitta Gemini klienti (zaxira modellar bilan)
    return get_service().llm


@clinic_required
def note_page(request, booking_pk):
    booking = get_object_or_404(_bookings(request).select_related("slot__doctor__specialty"), pk=booking_pk)
    note = VisitNote.objects.filter(booking=booking).first()
    fields = [(key, label, getattr(note, key) if note else "") for key, label in VisitNote.FIELDS]
    return render(request, "panel/note.html", {"booking": booking, "note": note, "fields": fields})


@clinic_required
@require_POST
def note_process(request, booking_pk):
    """Audio yoki matndan AI yozuv qoralamasi (saqlamaydi — shifokor tekshirib saqlaydi)."""
    booking = get_object_or_404(_bookings(request), pk=booking_pk)
    note = VisitNote.objects.filter(booking=booking).first()
    if note and note.status == VisitNote.FINAL:
        return JsonResponse({"error": "Yozuv tasdiqlangan — o'zgartirib bo'lmaydi."}, status=409)
    audio = request.FILES.get("audio")
    transcript = (request.POST.get("transcript") or "").strip()
    try:
        if audio is not None:
            mime = (audio.content_type or "").split(";")[0].strip().lower()
            if mime not in NOTE_AUDIO_TYPES:
                return JsonResponse({"error": "Bu audio formati qo'llab-quvvatlanmaydi."}, status=400)
            if audio.size > NOTE_AUDIO_MAX_BYTES:
                return JsonResponse({"error": "Audio juda uzun (7 daqiqagacha)."}, status=400)
            result = _scribe_llm().scribe(audio_bytes=audio.read(), mime_type=mime)
            result["source"] = "audio"
        elif transcript:
            result = _scribe_llm().scribe(transcript=transcript[:20000])
            result["source"] = "text"
        else:
            return JsonResponse({"error": "Audio yozing yoki suhbat matnini kiriting."}, status=400)
    except LLMError:
        return JsonResponse({"error": "AI hozir javob bermadi. Bir daqiqadan keyin qayta urinib ko'ring."}, status=503)
    if not (result.get("transcript") or "").strip():
        return JsonResponse({"error": "Audioda nutq topilmadi. Mikrofon yaqinroq bo'lsin va qayta yozing."}, status=422)
    return JsonResponse(result)


@clinic_required
@require_POST
def note_save(request, booking_pk):
    booking = get_object_or_404(_bookings(request), pk=booking_pk)
    note = VisitNote.objects.filter(booking=booking).first()
    if note and note.status == VisitNote.FINAL:
        messages.error(request, "Yozuv allaqachon tasdiqlangan.")
        return redirect("panel:note", booking_pk=booking.pk)
    note = note or VisitNote(booking=booking, created_by=request.user)
    for key, _ in VisitNote.FIELDS:
        setattr(note, key, (request.POST.get(key) or "").strip()[:5000])
    note.transcript = (request.POST.get("transcript") or "").strip()[:30000]
    if request.POST.get("source") in ("audio", "text"):
        note.source = request.POST["source"]
    if not any(getattr(note, key) for key, _ in VisitNote.FIELDS):
        messages.error(request, "Yozuv bo'sh — avval suhbatni yozib oling yoki maydonlarni to'ldiring.")
        return redirect("panel:note", booking_pk=booking.pk)
    if request.POST.get("action") == "final":
        note.status = VisitNote.FINAL
        note.finalized_at = timezone.now()
        messages.success(request, "Yozuv tasdiqlandi va saqlandi.")
    else:
        messages.success(request, "Qoralama saqlandi.")
    note.save()
    return redirect("panel:note", booking_pk=booking.pk)


def _note(request, pk):
    return get_object_or_404(
        VisitNote.objects.select_related("booking__slot__doctor__specialty__clinic"),
        pk=pk, booking__slot__doctor__specialty__clinic=request.clinic)


@clinic_required
def note_print(request, pk):
    note = _note(request, pk)
    fields = [(label, getattr(note, key)) for key, label in VisitNote.FIELDS]
    return render(request, "panel/note_print.html", {"note": note, "b": note.booking, "fields": fields})


@clinic_required
def note_json(request, pk):
    note = _note(request, pk)
    resp = JsonResponse(note.as_dict(), json_dumps_params={"ensure_ascii": False, "indent": 2})
    resp["Content-Disposition"] = f'attachment; filename="yozuv_{note.id}.json"'
    return resp


@clinic_required
def notes(request):
    items = (VisitNote.objects.filter(booking__slot__doctor__specialty__clinic=request.clinic)
             .select_related("booking__slot__doctor__specialty").order_by("-updated_at")[:200])
    return render(request, "panel/notes.html", {"notes": items, "today": timezone.localdate()})


@clinic_required
def notes_export(request):
    """Excel (.xlsx): ixtiyoriy ?from=YYYY-MM-DD&to=YYYY-MM-DD (qabul sanasi bo'yicha)."""
    qs = VisitNote.objects.filter(booking__slot__doctor__specialty__clinic=request.clinic)
    if request.GET.get("from") or request.GET.get("to"):
        start, end = _date_param(request, "from"), _date_param(request, "to")
        qs = qs.filter(booking__slot__date__range=(min(start, end), max(start, end)))
    if request.GET.get("status") == "final":
        qs = qs.filter(status="final")
    return notes_xlsx_response(qs)
