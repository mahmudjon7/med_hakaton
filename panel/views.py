"""Klinika paneli: qabullar, shifokorlar va ularning jadvali, mutaxassisliklar.

Har so'rov bitta klinikaga bog'langan (request.clinic): klinika admini faqat o'z klinikasini ko'radi,
platforma egasi (superuser) esa /super/ dan tanlangan klinikaga "kiradi".
"""
import datetime as dt
import json
from functools import wraps

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.db.models import Count, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.services.usage import record as record_usage
from core.exports import bookings_csv_response, notes_xlsx_response
from core.models import WEEKDAY_CHOICES, Booking, Clinic, ClinicStaff, Doctor, ScribeAudio, Slot, Specialty, VisitNote
from core.services.audio_store import save_audio
from core.services.dose_check import ungrounded_doses
from core.services.drug_check import med_flags
from core.services.llm import LLMError
from core.services import scheduling
from core.services.scribe_style import checks, draft_snapshot, style_examples
from core.services.secure import normalize_passport, normalize_pinfl
from core.services.local_llm import frozen
from core.services.stt import own_stt

from .forms import DoctorAccessForm, DoctorForm, DoctorSelfForm, SpecialtyForm

WEEKDAYS = dict(WEEKDAY_CHOICES)
SESSION_CLINIC = "super_clinic_id"


def get_user_clinic(request):
    """Foydalanuvchi hozir ishlayotgan klinika yoki None."""
    user = request.user
    if not user.is_authenticated or not user.is_active:
        return None
    host_clinic = getattr(request, "host_clinic", None)  # klinika subdomeni (masalan klinika-1.byteforce-team.uz)
    staff = getattr(user, "clinic_staff", None)
    if staff is not None:
        # Klinika subdomenida faqat shu klinikaning xodimi ishlaydi
        if host_clinic is not None and staff.clinic_id != host_clinic.id:
            return None
        return staff.clinic
    if user.is_superuser:
        if host_clinic is not None:
            return host_clinic
        cid = request.session.get(SESSION_CLINIC)
        return Clinic.objects.filter(id=cid).first() if cid else None
    return None


def admin_entry(request, rest=""):
    """/admin — web admin panelga kirish: platforma egasi Super panelga, klinika xodimi klinika paneliga."""
    user = request.user
    if getattr(request, "host_clinic", None) is not None:
        return redirect("panel:dashboard")  # klinika subdomenida /admin — shu klinika paneli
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
                if request.resolver_match and request.resolver_match.url_name == "doctors":
                    messages.info(request, "AI-kotib kaliti: klinikani tanlang («Panelga kirish»), so'ng "
                                           "«Shifokorlar» ro'yxatida kerakli shifokor qatoridagi «🔑 Bot kaliti».")
                return redirect("super:clinics")
            host_clinic = getattr(request, "host_clinic", None)
            staff = getattr(request.user, "clinic_staff", None)
            if host_clinic is not None and staff is not None:
                msg = (f"Bu «{host_clinic.name}» klinikasining paneli. "
                       "O'z klinikangiz manzilidan kiring yoki shu klinika akkaunti bilan kiring.")
            else:
                msg = "Sizning akkauntingiz hech qaysi klinikaga biriktirilmagan."
            # Sessiya yopiladi: aks holda login sahifasi kirgan foydalanuvchini qaytarib, cheksiz aylanish bo'ladi
            logout(request)
            messages.error(request, msg)
            return redirect("panel:login")
        request.clinic = clinic
        # Shifokor roli: hamma querysetlar (_doctors/_bookings/_slots/_notes) faqat o'zi bilan cheklanadi
        staff = getattr(request.user, "clinic_staff", None)
        request.doctor = None
        if staff is not None and staff.role == ClinicStaff.DOCTOR:
            if staff.doctor is None or not staff.doctor.active:
                logout(request)
                messages.error(request, "Shifokor akkauntingiz faol emas. Klinika admini bilan bog'laning.")
                return redirect("panel:login")
            request.doctor = staff.doctor
        return view(request, *args, **kwargs)
    return wrapper


def admin_required(view):
    """Faqat klinika admini (yoki platforma egasi): shifokor bu sahifaga kira olmaydi."""
    @wraps(view)
    @clinic_required
    def wrapper(request, *args, **kwargs):
        if request.doctor is not None:
            messages.error(request, "Bu bo'lim faqat klinika admini uchun.")
            return redirect("panel:dashboard")
        return view(request, *args, **kwargs)
    return wrapper


# --- klinika (shifokor bo'lsa — faqat o'zi) bo'yicha filtrlangan querysetlar ---

def _doctors(request):
    qs = Doctor.objects.filter(specialty__clinic=request.clinic)
    return qs.filter(pk=request.doctor.pk) if getattr(request, "doctor", None) else qs


def _bookings(request):
    qs = Booking.objects.filter(slot__doctor__specialty__clinic=request.clinic)
    return qs.filter(slot__doctor=request.doctor) if getattr(request, "doctor", None) else qs


def _slots(request):
    qs = Slot.objects.filter(doctor__specialty__clinic=request.clinic)
    return qs.filter(doctor=request.doctor) if getattr(request, "doctor", None) else qs


def _notes(request):
    # Yozuv shifokor orqali topiladi: qabulli (panel) va qabulsiz (Telegram botga yuborilgan audio) yozuvlar
    qs = VisitNote.objects.filter(doctor__specialty__clinic=request.clinic)
    return qs.filter(doctor=request.doctor) if getattr(request, "doctor", None) else qs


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

@admin_required
def doctors(request):
    today = timezone.localdate()
    items = (
        _doctors(request).select_related("specialty", "account__user")
        .annotate(upcoming=Count("slots__bookings", filter=Q(
            slots__bookings__status=Booking.ACTIVE, slots__date__gte=today)))
        .order_by("-active", "specialty__name", "full_name")
    )
    return render(request, "panel/doctors.html", {"doctors": items})


@clinic_required
def doctor_form(request, pk=None):
    if request.doctor is not None and pk is None:
        return redirect("panel:doctor_edit", pk=request.doctor.pk)  # shifokor yangi shifokor qo'sha olmaydi
    doctor = get_object_or_404(_doctors(request), pk=pk) if pk else None
    if request.doctor is not None:
        form = DoctorSelfForm(request.POST or None, instance=doctor)
    else:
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
    ctx = {"form": form, "doctor": doctor}
    if doctor is not None and request.doctor is not None:  # shifokor o'z sahifasida botga ulanish kalitini oladi
        ctx.update(bot_key_context(request, doctor))
    return render(request, "panel/doctor_form.html", ctx)


@admin_required
@require_POST
def doctor_delete(request, pk):
    doctor = get_object_or_404(_doctors(request), pk=pk)
    if Booking.objects.filter(slot__doctor=doctor).exists() or VisitNote.objects.filter(doctor=doctor).exists():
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

@admin_required
def specialties(request):
    items = _specialties(request).annotate(n=Count("doctors", filter=Q(doctors__active=True)))
    return render(request, "panel/specialties.html", {"specialties": items})


@admin_required
def specialty_form(request, pk=None):
    spec = get_object_or_404(_specialties(request), pk=pk) if pk else None
    form = SpecialtyForm(request.POST or None, instance=spec, clinic=request.clinic)
    if request.method == "POST" and form.is_valid():
        spec = form.save()
        messages.success(request, f"{spec.name} saqlandi.")
        return redirect("panel:specialties")
    return render(request, "panel/specialty_form.html", {"form": form, "spec": spec})


@admin_required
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

NOTE_AUDIO_MAX_BYTES = 15 * 1024 * 1024          # ~7 daqiqa WAV yoki ~30+ daqiqa mp3/ogg (Gemini inline < 20 MB)
# Brauzer/Telegram turlicha MIME beradi -> Gemini tushunadigan turga keltiramiz
NOTE_AUDIO_TYPES = {
    "audio/wav": "audio/wav", "audio/x-wav": "audio/wav", "audio/wave": "audio/wav", "audio/vnd.wave": "audio/wav",
    "audio/ogg": "audio/ogg", "audio/opus": "audio/ogg", "application/ogg": "audio/ogg",
    "audio/mpeg": "audio/mp3", "audio/mp3": "audio/mp3",
    "audio/aac": "audio/aac", "audio/x-aac": "audio/aac",
    "audio/mp4": "audio/mp4", "audio/x-m4a": "audio/mp4", "audio/m4a": "audio/mp4",
    "audio/flac": "audio/flac", "audio/x-flac": "audio/flac",
    "audio/aiff": "audio/aiff", "audio/x-aiff": "audio/aiff",
}
NOTE_AUDIO_EXT = {"wav": "audio/wav", "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg",
                  "mp3": "audio/mp3", "aac": "audio/aac", "m4a": "audio/mp4", "flac": "audio/flac",
                  "aif": "audio/aiff", "aiff": "audio/aiff"}


def _audio_mime(upload):
    """Fayl turi: avval MIME, bo'lmasa (masalan application/octet-stream) — kengaytma bo'yicha."""
    mime = (upload.content_type or "").split(";")[0].strip().lower()
    if mime in NOTE_AUDIO_TYPES:
        return NOTE_AUDIO_TYPES[mime]
    ext = (upload.name or "").rsplit(".", 1)[-1].lower() if "." in (upload.name or "") else ""
    return NOTE_AUDIO_EXT.get(ext)


def _scribe_llm():
    from core.views import get_service  # bitta Gemini klienti (zaxira modellar bilan)
    return get_service().llm


def _note_page(request, note, booking):
    """AI-kotib sahifasi: qabulga bog'langan yozuv (booking) yoki botdan kelgan qabulsiz yozuv (note)."""
    if booking is None and note is None:  # yangi qabulsiz yozuv (telefon/panel): saqlangach yozuvga aylanadi
        d = request.doctor
        now = timezone.localtime()
        hdr = {"name": "Yangi bemor", "date": now.date(), "time": now.strftime("%H:%M"), "phone": "", "new": True}
        save_url = reverse("panel:note_new_save")
        process_url = reverse("panel:note_new_process")
    elif booking is not None:
        d = booking.slot.doctor
        hdr = {"name": booking.patient_name, "date": booking.slot.date, "time": booking.slot.start_time.strftime("%H:%M"),
               "phone": booking.phone}
        save_url = reverse("panel:note_save", args=[booking.pk])
        process_url = reverse("panel:note_process", args=[booking.pk])
    else:
        d = note.the_doctor
        hdr = {"name": note.patient_label, "date": note.visit_date, "time": note.visit_time, "phone": "", "bot": True}
        save_url = reverse("panel:note_save_pk", args=[note.pk])
        process_url = reverse("panel:note_process_pk", args=[note.pk])
    hdr.update(doctor=d.full_name if d else "", specialty=d.specialty.name if d else "")
    fields = [(key, label, getattr(note, key) if note else "") for key, label in VisitNote.FIELDS]
    patient = [(key, label, getattr(note, key) if note else "") for key, label in VisitNote.PATIENT_FIELDS]
    vitals = [(key, label, (note.vitals or {}).get(key, "") if note else "") for key, label in VisitNote.VITALS]
    meds = (note.medications if note and note.medications else []) or [{}]
    return render(request, "panel/note.html", {"booking": booking, "note": note, "hdr": hdr, "save_url": save_url,
                                               "process_url": process_url, "fields": fields, "patient": patient,
                                               "vitals": vitals, "meds": meds, "med_keys": VisitNote.MED_KEYS, "own_stt": own_stt(),
                                               "frozen": frozen(),
                                               "checks": checks(note) if note and note.status != VisitNote.FINAL else []})


@clinic_required
def note_page(request, booking_pk):
    booking = get_object_or_404(_bookings(request).select_related("slot__doctor__specialty"), pk=booking_pk)
    return _note_page(request, VisitNote.objects.filter(booking=booking).first(), booking)


def _doctor_required(view):
    """Qabulsiz yangi yozuv faqat shifokor akkauntidan (yozuv kimning nomidan ekani aniq bo'lishi uchun)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.doctor is None:
            messages.error(request, "Yangi yozuvni shifokor akkaunti ochadi (klinika admini — «Qabullar» orqali).")
            return redirect("panel:notes")
        return view(request, *args, **kwargs)
    return wrapper


@clinic_required
@_doctor_required
def note_new(request):
    """Qabulsiz yangi yozuv: telefonda ochib, suhbatni yozish (kengaytma uni DMED formasiga joylaydi)."""
    return _note_page(request, None, None)


@clinic_required
@_doctor_required
@require_POST
def note_new_process(request):
    return _process(request, None, request.doctor)


@clinic_required
@_doctor_required
@require_POST
def note_new_save(request):
    note = VisitNote(doctor=request.doctor, created_by=request.user, source="audio" if request.POST.get("audio_id") else "text")
    apply_note_post(note, request.POST)
    if not any(getattr(note, key) for key, _ in VisitNote.FIELDS):
        messages.error(request, "Yozuv bo'sh — avval suhbatni yozib oling yoki maydonlarni to'ldiring.")
        return redirect("panel:note_new")
    if request.POST.get("action") == "final":
        note.status = VisitNote.FINAL
        note.finalized_at = timezone.now()
    note.save()
    _link_audio(request, note)
    messages.success(request, "Yozuv saqlandi. Kompyuterdagi kengaytmada «Qabul»ni tanlab DMED formasini to'ldiring.")
    return redirect("panel:note_detail", pk=note.pk)


@clinic_required
def note_detail(request, pk):
    """Yozuvni id bo'yicha ochish: qabulli bo'lsa qabul sahifasiga, botdan kelgan bo'lsa shu yerda."""
    note = _note(request, pk)
    if note.booking_id:
        return redirect("panel:note", booking_pk=note.booking_id)
    return _note_page(request, note, None)


def _process(request, note, doctor=None):
    """Audio yoki matndan AI yozuv qoralamasi (saqlamaydi — shifokor tekshirib saqlaydi)."""
    # AI-kotib — obuna xizmati: obunasi tugagan/o'chirilgan klinikada yangi yozuv tuzilmaydi (eskilari ochiq)
    if not request.clinic.service_ok and not request.user.is_superuser:
        return JsonResponse({"error": "Klinika obunasi faol emas — AI-kotib vaqtincha ishlamaydi. "
                                      "Klinika admini platforma bilan bog'lansin."}, status=402)
    if note and note.status == VisitNote.FINAL:
        return JsonResponse({"error": "Yozuv tasdiqlangan — o'zgartirib bo'lmaydi."}, status=409)
    audio = request.FILES.get("audio")
    transcript = (request.POST.get("transcript") or "").strip()
    style = style_examples(doctor) if doctor is not None else ""  # shifokor uslubi (tashxis o'rganilmaydi)
    kw = {"style": style} if style else {}
    try:
        if audio is not None:
            mime = _audio_mime(audio)
            if not mime:
                return JsonResponse({"error": "Bu audio formati qo'llab-quvvatlanmaydi (mp3, ogg, m4a, wav, aac, flac)."},
                                    status=400)
            if audio.size > NOTE_AUDIO_MAX_BYTES:
                return JsonResponse({"error": "Audio fayl juda katta (15 MB gacha)."}, status=400)
            audio_bytes = audio.read()
            result = _scribe_llm().scribe(audio_bytes=audio_bytes, mime_type=mime, **kw)
            result["source"] = "audio"
        elif transcript:
            result = _scribe_llm().scribe(transcript=transcript[:20000], **kw)
            result["source"] = "text"
        else:
            return JsonResponse({"error": "Audio yozing yoki suhbat matnini kiriting."}, status=400)
    except LLMError:
        return JsonResponse({"error": "AI hozir javob bermadi. Bir daqiqadan keyin qayta urinib ko'ring."}, status=503)
    transcript_raw = result.pop("transcript_raw", "")  # to'liq matn brauzerga chiqmaydi
    record_usage(request.clinic, doctor, "panel", result)
    if not (result.get("transcript") or "").strip():
        return JsonResponse({"error": "Audioda nutq topilmadi. Mikrofon yaqinroq bo'lsin va qayta yozing."}, status=422)
    result["checks"] = checks(result)
    result["med_flags"] = med_flags(result.get("medications"))  # «... demoqchimisiz?» tugmasi
    # Dozalar suhbatdan olinganmi: aytilmagan raqam bo'lsa — qizil belgi va ogohlantirish
    result["dose_flags"] = ungrounded_doses(result.get("medications"), transcript_raw or result.get("transcript") or transcript)
    result["checks"] = [f"«{f['name']}» dozasi «{f['dose']}» — bu raqam suhbatda aytilmagan, tekshiring"
                        for f in result["dose_flags"]] + result["checks"]
    if audio is not None:
        # Klinika rozi bo'lsa: shifrlab saqlanadi, yozuv saqlanganda unga bog'lanadi (audio_id formada qaytadi)
        rec = save_audio(request.clinic, doctor, audio_bytes, mime, transcript_raw)
        result["audio_id"] = rec.pk if rec else None
    return JsonResponse(result)


@clinic_required
@require_POST
def note_process(request, booking_pk):
    booking = get_object_or_404(_bookings(request), pk=booking_pk)
    return _process(request, VisitNote.objects.filter(booking=booking).first(), booking.slot.doctor)


@clinic_required
@require_POST
def note_process_pk(request, pk):
    note = _note(request, pk)
    return _process(request, note, note.the_doctor)


def apply_note_post(note, post):
    """Formadagi maydonlarni yozuvga yozadi (saqlamaydi)."""
    for key, _ in VisitNote.FIELDS:
        setattr(note, key, (post.get(key) or "").strip()[:5000])
    for key, _ in VisitNote.PATIENT_FIELDS:
        setattr(note, key, (post.get(key) or "").strip()[:VisitNote._meta.get_field(key).max_length])
    # Tuzilgan qism: ko'rsatkichlar, dorilar jadvali, tahlillar, allergiya, MKB-10
    note.vitals = {k: (post.get(f"v_{k}") or "").strip()[:40] for k, _ in VisitNote.VITALS}
    cols = {k: post.getlist(f"med_{k}") for k, _ in VisitNote.MED_KEYS}
    meds = []
    for i in range(min(len(cols["name"]), 20)):
        row = {k: (cols[k][i] if i < len(cols[k]) else "").strip()[:120] for k, _ in VisitNote.MED_KEYS}
        if row["name"]:
            meds.append(row)
    note.medications = meds
    note.tests_ordered = (post.get("tests_ordered") or "").strip()[:3000]
    note.allergies = (post.get("allergies") or "").strip()[:300]
    note.icd10 = (post.get("icd10") or "").strip().upper()[:40]
    note.transcript = (post.get("transcript") or "").strip()[:30000]
    if post.get("source") in ("audio", "text", "telegram"):
        note.source = post["source"]
    note.patient_passport = normalize_passport(note.patient_passport)
    note.patient_pinfl = normalize_pinfl(note.patient_pinfl)
    raw = post.get("ai_draft") or ""
    if raw and not note.ai_draft and len(raw) < 60000:  # panelda AI natijasi — birinchi marta saqlanadi
        try:
            note.ai_draft = draft_snapshot(json.loads(raw))
        except ValueError:
            pass


def _save(request, note, back):
    if note.pk and note.status == VisitNote.FINAL:
        messages.error(request, "Yozuv allaqachon tasdiqlangan.")
        return redirect(back)
    apply_note_post(note, request.POST)
    if not any(getattr(note, key) for key, _ in VisitNote.FIELDS):
        messages.error(request, "Yozuv bo'sh — avval suhbatni yozib oling yoki maydonlarni to'ldiring.")
        return redirect(back)
    if request.POST.get("action") == "final":
        note.status = VisitNote.FINAL
        note.finalized_at = timezone.now()
        messages.success(request, "Yozuv tasdiqlandi va saqlandi.")
    else:
        messages.success(request, "Qoralama saqlandi.")
    note.save()
    _link_audio(request, note)
    return redirect(back)


def _link_audio(request, note):
    """Panelda yozilgan audio (o'qitish uchun saqlangan) — yozuvga bog'lanadi; shifokor tuzatgan transkript —
    o'qitish uchun «to'g'ri javob». Faqat shu klinikaning, hali bog'lanmagan audiosi."""
    rec = None
    raw = str(request.POST.get("audio_id") or "")
    if raw.isdigit():
        rec = ScribeAudio.objects.filter(pk=int(raw), clinic=request.clinic, note__isnull=True).first()
        if rec:
            rec.note = note
    rec = rec or ScribeAudio.objects.filter(note=note).first()
    if rec is None:
        return
    # Ko'rinadigan transkriptda raqamlar yashirin: shifokor uni o'zgartirmagan bo'lsa, AI'ning to'liq matni qoladi
    from core.services.secure import mask_ids_in_text
    if note.transcript and note.transcript != mask_ids_in_text(rec.transcript_ai):
        rec.transcript_fixed = note.transcript
    rec.save()


@clinic_required
@require_POST
def note_save(request, booking_pk):
    booking = get_object_or_404(_bookings(request), pk=booking_pk)
    note = VisitNote.objects.filter(booking=booking).first() or VisitNote(booking=booking, created_by=request.user)
    return _save(request, note, reverse("panel:note", args=[booking.pk]))


@clinic_required
@require_POST
def note_save_pk(request, pk):
    note = _note(request, pk)
    return _save(request, note, reverse("panel:note_detail", args=[note.pk]))


def _note(request, pk):
    return get_object_or_404(_notes(request).select_related("doctor__specialty__clinic", "booking__slot"), pk=pk)


@clinic_required
def note_print(request, pk):
    note = _note(request, pk)
    fields = [(label, getattr(note, key)) for key, label in VisitNote.FIELDS]
    vitals = [(label, (note.vitals or {}).get(key)) for key, label in VisitNote.VITALS if (note.vitals or {}).get(key)]
    return render(request, "panel/note_print.html", {"note": note, "d": note.the_doctor, "fields": fields,
                                                     "vitals": vitals})


@clinic_required
def note_json(request, pk):
    note = _note(request, pk)
    resp = JsonResponse(note.as_dict(), json_dumps_params={"ensure_ascii": False, "indent": 2})
    resp["Content-Disposition"] = f'attachment; filename="yozuv_{note.id}.json"'
    return resp


@clinic_required
def notes(request):
    items = (_notes(request)
             .select_related("doctor__specialty", "booking__slot").order_by("-updated_at")[:200])
    ctx = {"notes": items, "today": timezone.localdate()}
    if request.doctor is not None:  # shifokor: botga ulanish kaliti shu yerda — AI-kotibning asosiy yo'li
        ctx.update(bot_key_context(request, request.doctor))
    return render(request, "panel/notes.html", ctx)


@clinic_required
def notes_export(request):
    """Excel (.xlsx): ixtiyoriy ?from=YYYY-MM-DD&to=YYYY-MM-DD (qabul sanasi bo'yicha)."""
    qs = _notes(request)
    if request.GET.get("from") or request.GET.get("to"):
        start, end = _date_param(request, "from"), _date_param(request, "to")
        rng = (min(start, end), max(start, end))
        qs = qs.filter(Q(booking__slot__date__range=rng) | Q(booking__isnull=True, created_at__date__range=rng))
    if request.GET.get("status") == "final":
        qs = qs.filter(status="final")
    return notes_xlsx_response(qs)


# --- shifokorlarga panelga kirish berish (faqat klinika admini) ---

ACCESS_SESSION = "doctor_access_credentials"


def _new_password():
    import secrets
    return secrets.token_urlsafe(9)


@admin_required
def doctor_access(request, pk):
    """Shifokorga login berish, parolni yangilash yoki kirishni olib qo'yish. Parol faqat bir marta ko'rsatiladi."""
    from django.contrib.auth import get_user_model

    doctor = get_object_or_404(_doctors(request).select_related("specialty"), pk=pk)
    account = ClinicStaff.objects.filter(doctor=doctor).select_related("user").first()
    form = DoctorAccessForm(request.POST or None, initial={"username": suggested_username(doctor)})
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create" and account is None and form.is_valid():
            password = _new_password()
            user = get_user_model().objects.create_user(username=form.cleaned_data["username"], password=password)
            ClinicStaff.objects.create(user=user, clinic=request.clinic, role=ClinicStaff.DOCTOR, doctor=doctor)
            request.session[ACCESS_SESSION] = {"doctor": doctor.full_name, "username": user.username, "password": password}
            messages.success(request, f"{doctor.full_name} uchun panelga kirish yaratildi.")
            return redirect("panel:doctor_access", pk=pk)
        if action == "reset" and account is not None:
            password = _new_password()
            account.user.set_password(password)
            account.user.save(update_fields=["password"])
            request.session[ACCESS_SESSION] = {"doctor": doctor.full_name, "username": account.user.username,
                                               "password": password}
            messages.success(request, "Yangi parol yaratildi. Eski parol endi ishlamaydi.")
            return redirect("panel:doctor_access", pk=pk)
        if action == "remove" and account is not None:
            account.user.delete()  # ClinicStaff ham o'chadi; shifokor va uning qabullari qoladi
            messages.success(request, f"{doctor.full_name} endi panelga kira olmaydi.")
            return redirect("panel:doctors")
    creds = request.session.pop(ACCESS_SESSION, None)
    return render(request, "panel/doctor_access.html", {"doctor": doctor, "account": account, "form": form,
                                                        "creds": creds, **bot_key_context(request, doctor)})


def suggested_username(doctor):
    import re
    base = re.sub(r"[^a-z0-9]+", "", doctor.full_name.lower().replace("dr.", "").split("(")[0].split()[-1]
                  if doctor.full_name.split() else "") or "shifokor"
    return f"{base}{doctor.pk}"


# --- Shifokorni klinika botiga ulash (AI-kotib Telegram orqali) ---

BOT_KEY_SESSION = "doctor_bot_key"


@clinic_required
@require_POST
def doctor_bot_key(request, pk):
    """Bir martalik kalit: shifokor o'zi (o'z sahifasida) yoki klinika admini oladi. Kalit bir marta ko'rsatiladi."""
    from core.models import DoctorBotKey
    doctor = get_object_or_404(_doctors(request), pk=pk)
    key = DoctorBotKey.issue(doctor)
    request.session[BOT_KEY_SESSION] = {"doctor": doctor.pk, "code": key.code,
                                        "expires": timezone.localtime(key.expires_at).strftime("%H:%M")}
    return redirect(_bot_back(request, doctor))


@clinic_required
@require_POST
def doctor_bot_unlink(request, pk):
    doctor = get_object_or_404(_doctors(request), pk=pk)
    doctor.telegram_user_id = ""
    doctor.save(update_fields=["telegram_user_id"])
    messages.success(request, f"{doctor.full_name} Telegram botdan uzildi.")
    return redirect(_bot_back(request, doctor))


def _bot_back(request, doctor):
    if request.doctor is not None:
        return reverse("panel:notes") + "#bot"
    return reverse("panel:doctor_access", args=[doctor.pk]) + "#bot"


def bot_key_context(request, doctor):
    data = request.session.get(BOT_KEY_SESSION)
    if data and data.get("doctor") == doctor.pk:
        request.session.pop(BOT_KEY_SESSION)
    else:
        data = None
    return {"bot_doctor": doctor, "bot_key": data, "bot_username": request.clinic.telegram_bot_username}


# --- Oylik hisobot (AI-kotib yozuvlari): statistika + Excel («Oylik hisobot», «DMED uchun») ---

MONTHS_UZ = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr",
             "noyabr", "dekabr"]


def _month_bounds(raw):
    today = timezone.localdate()
    try:
        y, m = (int(x) for x in (raw or "").split("-")[:2])
        start = dt.date(y, m, 1)
    except (ValueError, TypeError):
        start = today.replace(day=1)
    end = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return start, end


def month_report(qs):
    from collections import Counter

    from core.services.scribe_style import corrections

    notes = list(qs.select_related("doctor__specialty", "booking__slot"))
    final = [n for n in notes if n.status == VisitNote.FINAL]
    patients = {(n.patient_label or "").strip().lower() for n in notes if (n.patient_label or "").strip()}
    with_draft = [n for n in final if n.ai_draft]
    fixed = sum(1 for n in with_draft if corrections(n))
    icd = Counter((n.icd10, n.diagnosis.strip()) for n in final if n.diagnosis.strip())
    meds = Counter((m.get("name") or "").strip().capitalize() for n in final for m in (n.medications or [])
                   if (m.get("name") or "").strip())
    per_doc = Counter(n.the_doctor.full_name for n in notes if n.the_doctor)
    per_doc_final = Counter(n.the_doctor.full_name for n in final if n.the_doctor)
    summary = [("Jami yozuvlar", len(notes)), ("Tasdiqlangan", len(final)), ("Qoralama", len(notes) - len(final)),
               ("Bemorlar", len(patients)), ("Telegram bot orqali", sum(1 for n in notes if n.source == "telegram")),
               ("Shifokor tuzatgan (AI qoralamasidan)", f"{fixed} / {len(with_draft)}" if with_draft else "—")]
    return {"summary": summary,
            "icd": [(code, dx, cnt) for (code, dx), cnt in icd.most_common(15)],
            "meds": meds.most_common(15),
            "per_doctor": [(name, cnt, per_doc_final.get(name, 0)) for name, cnt in per_doc.most_common()]}


@clinic_required
def report(request):
    start, end = _month_bounds(request.GET.get("oy"))
    qs = _notes(request).filter(Q(booking__slot__date__range=(start, end)) |
                                Q(booking__isnull=True, created_at__date__range=(start, end)))
    data = month_report(qs)
    if request.doctor is not None:
        data["per_doctor"] = []
    if request.GET.get("excel"):
        return notes_xlsx_response(qs, filename_prefix=f"oylik_hisobot_{start:%Y_%m}", report=data)
    return render(request, "panel/report.html", {**data, "month_value": f"{start:%Y-%m}",
                                                 "month_label": f"{start.year}-yil {MONTHS_UZ[start.month - 1]}"})
