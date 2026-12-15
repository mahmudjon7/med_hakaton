"""103 mobil ilova (telefon uchun PWA): brigada shifokori chaqiruv kartasini ovozdan to'ldiradi.

Kirish: panel login/paroli yoki paneldan olingan kalit (QK-XXXX-XXXX). Faqat «103 stansiyasi» turidagi
klinika xodimlari. Shifokor (brigada) o'z chaqiruvlarini yuritadi, stansiya admini hammasini ko'radi.
AI faqat tibbiy qismni taklif qiladi; natija va yopishni shifokor o'zi tanlaydi.
"""
import datetime as dt
from functools import wraps

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.services.usage import record as record_usage
from core.bot_api import AUDIO_MAX_BYTES
from core.models import Clinic, ClinicStaff, EmergencyCall, ExtensionKey, VisitNote
from core.services import daily_report
from core.services.audio_level import QUIET_GAIN, normalize_wav
from core.services.audio_store import save_audio
from core.services.llm import LLMError
from core.services.scribe_style import checks, draft_snapshot
from core.views import _rate_limited, get_service

NOTE_FIELDS = [("complaint", "Shikoyatlar"), ("history", "Anamnez"), ("examination", "Ko'rik (obyektiv holat)"),
               ("diagnosis", "Tashxis (shifokor aytgani)"), ("plan", "Ko'rsatilgan yordam / tavsiya")]
VITALS = [("bp", "Qon bosimi"), ("pulse", "Puls"), ("temp", "Harorat"), ("spo2", "SpO₂"), ("resp", "Nafas soni")]
PATIENT = [("patient_full_name", "Bemor F.I.Sh."), ("patient_birth", "Yoshi / tug'ilgan sana"),
           ("patient_gender", "Jinsi")]


def _staff(user):
    staff = getattr(user, "clinic_staff", None) if user.is_authenticated and user.is_active else None
    if staff is None or staff.clinic.kind != Clinic.AMBULANCE:
        return None
    if staff.role == ClinicStaff.DOCTOR and (staff.doctor is None or not staff.doctor.active):
        return None
    return staff


def staff_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        staff = _staff(request.user)
        if staff is None:
            if request.user.is_authenticated:
                logout(request)
                request.session["amb_msg"] = "Bu akkaunt 103 stansiyasiga biriktirilmagan."
            return redirect(reverse("ambulance:login") + "?next=" + request.get_full_path())
        request.staff = staff
        request.doctor = staff.doctor if staff.role == ClinicStaff.DOCTOR else None
        return view(request, *args, **kwargs)
    return wrapper


def _calls(request):
    qs = EmergencyCall.objects.filter(doctor__specialty__clinic=request.staff.clinic)
    return qs.filter(doctor=request.doctor) if request.doctor else qs


def login_view(request):
    nxt = request.GET.get("next") or request.POST.get("next") or reverse("ambulance:home")
    if not nxt.startswith("/103/"):
        nxt = reverse("ambulance:home")
    error = request.session.pop("amb_msg", "")
    if request.method == "POST":
        if _rate_limited(f"amb_login:{request.META.get('REMOTE_ADDR', '?')}"):
            error = "Juda ko'p urinish. Bir daqiqadan keyin."
        else:
            user = None
            code = ExtensionKey.normalize(request.POST.get("key"))
            if code:
                key = ExtensionKey.objects.filter(code=code).first()
                staff = ClinicStaff.objects.filter(doctor=key.doctor).select_related("user").first() \
                    if key and key.valid else None
                if staff is not None:
                    key.used_at = timezone.now()
                    key.save(update_fields=["used_at"])
                    user = staff.user
            else:
                user = authenticate(request, username=(request.POST.get("username") or "").strip(),
                                    password=request.POST.get("password") or "")
            if user is not None and _staff(user) is not None:
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                request.session.set_expiry(60 * 60 * 24 * 30)   # telefonda 30 kun eslab qoladi
                return redirect(nxt)
            error = ("Kalit yoki login/parol noto'g'ri." if user is None
                     else "Bu akkaunt 103 stansiyasiga biriktirilmagan.")
    return render(request, "ambulance/login.html", {"error": error, "next": nxt})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("ambulance:login")


@staff_required
def home(request):
    today = timezone.localdate()
    calls = _calls(request).filter(received_at__date__gte=today - dt.timedelta(days=1)).select_related("doctor", "note")
    open_calls = [c for c in calls if not c.closed]
    done = [c for c in calls if c.closed]
    return render(request, "ambulance/home.html", {"open_calls": open_calls, "done": done[:30],
                                                   "today_count": sum(1 for c in calls
                                                                      if timezone.localtime(c.received_at).date() == today)})


@staff_required
def call_new(request):
    if request.doctor is None:
        return redirect("ambulance:home")
    if request.method == "POST":
        call = EmergencyCall.objects.create(
            doctor=request.doctor, address=(request.POST.get("address") or "").strip()[:300],
            reason=(request.POST.get("reason") or "").strip()[:300],
            priority=request.POST.get("priority") if request.POST.get("priority") in dict(EmergencyCall.PRIORITY_CHOICES)
            else EmergencyCall.URGENT)
        return redirect("ambulance:detail", pk=call.pk)
    return render(request, "ambulance/new.html", {"priorities": EmergencyCall.PRIORITY_CHOICES})


def _apply(call, post):
    note = call.note
    for key, _ in NOTE_FIELDS + PATIENT:
        if key in post:
            setattr(note, key, post.get(key, "").strip()[:4000])
    vitals = dict(note.vitals or {})
    for key, _ in VITALS:
        if key in post:
            vitals[key] = post.get(key, "").strip()[:40]
    note.vitals = vitals
    note.save()


@staff_required
def call_detail(request, pk):
    call = get_object_or_404(_calls(request).select_related("note", "doctor"), pk=pk)
    can_edit = request.doctor is not None and call.doctor_id == request.doctor.pk
    error = ""
    if request.method == "POST" and can_edit:
        call.address = (request.POST.get("address") or call.address).strip()[:300]
        call.reason = (request.POST.get("reason") or call.reason).strip()[:300]
        outcome = request.POST.get("outcome", "")
        call.outcome = outcome if outcome in dict(EmergencyCall.OUTCOME_CHOICES) else ""
        call.hospital = (request.POST.get("hospital") or "").strip()[:200]
        if call.note_id:
            _apply(call, request.POST)
        if request.POST.get("action") == "close":
            if not call.outcome:
                error = "Kartani yopish uchun natijani tanlang."
            elif call.outcome == EmergencyCall.HOSPITAL and not call.hospital:
                error = "Qaysi shifoxonaga olib ketilganini yozing."
            else:
                call.closed_at = timezone.now()
                if call.note_id and call.note.status != VisitNote.FINAL:
                    call.note.status = VisitNote.FINAL
                    call.note.finalized_at = timezone.now()
                    call.note.save(update_fields=["status", "finalized_at", "updated_at"])
        call.save()
        if not error:
            return redirect("ambulance:home" if call.closed else "ambulance:detail", **({} if call.closed else {"pk": pk}))
    note = call.note
    ctx = {"call": call, "can_edit": can_edit and not call.closed, "error": error,
           "outcomes": EmergencyCall.OUTCOME_CHOICES,
           "note_fields": [(k, label, getattr(note, k) if note else "") for k, label in NOTE_FIELDS],
           "patient": [(k, label, getattr(note, k) if note else "") for k, label in PATIENT],
           "vitals": [(k, label, (note.vitals or {}).get(k, "") if note else "") for k, label in VITALS],
           "checks": checks(note) if note else []}
    return render(request, "ambulance/detail.html", ctx)


@staff_required
@require_POST
def call_audio(request, pk):
    """Ovoz -> AI tibbiy qismni to'ldiradi (qoralama). Natija faqat shu shifokorga."""
    if request.doctor is None:
        return JsonResponse({"error": "Faqat brigada shifokori yozadi."}, status=403)
    call = get_object_or_404(EmergencyCall, pk=pk, doctor=request.doctor, closed_at__isnull=True)
    clinic = request.staff.clinic
    if not clinic.service_ok:
        return JsonResponse({"error": "Obuna faol emas — AI vaqtincha ishlamaydi."}, status=402)
    audio = request.FILES.get("audio")
    if audio is None or audio.size < 2000:
        return JsonResponse({"error": "Yozuv juda qisqa. Qayta yozing."}, status=400)
    if audio.size > AUDIO_MAX_BYTES:
        return JsonResponse({"error": "Audio juda katta (7 daqiqagacha)."}, status=400)
    if _rate_limited(f"amb_scribe:{request.doctor.pk}"):
        return JsonResponse({"error": "Juda ko'p so'rov. Bir daqiqadan keyin."}, status=429)
    data = audio.read()
    loud, gain = normalize_wav(data)
    try:
        result = get_service().llm.scribe(audio_bytes=loud, mime_type="audio/wav")
    except LLMError:
        return JsonResponse({"error": "AI hozir javob bermadi. Bir daqiqadan keyin qayta urining."}, status=503)
    transcript_raw = result.pop("transcript_raw", "")
    record_usage(request.staff.clinic, request.doctor, "103", result)
    if not (result.get("transcript") or "").strip():
        return JsonResponse({"error": "Audioda nutq topilmadi. Telefonni yaqinroq tuting."}, status=422)
    note = call.note or VisitNote(doctor=request.doctor, source="103", created_by=request.user)
    note.status = VisitNote.DRAFT
    note.ai_draft = draft_snapshot(result)
    for key, value in result.items():
        if hasattr(note, key) and key not in ("source", "status"):
            setattr(note, key, value)
    note.save()
    if call.note_id != note.pk:
        call.note = note
    if not call.reason and note.complaint:
        call.reason = note.complaint.splitlines()[0][:300]
    call.save()
    save_audio(clinic, request.doctor, data, "audio/wav", transcript_raw, note=note)
    warn = checks(note)
    if gain >= QUIET_GAIN:
        warn.insert(0, "Mikrofon juda past yozdi — telefonni og'izga yaqinroq tuting.")
    return JsonResponse({"ok": True, "checks": warn})


@staff_required
def report(request):
    day = timezone.localdate()
    facts = (daily_report.doctor_facts(request.doctor, day) if request.doctor
             else daily_report.clinic_facts(request.staff.clinic, day))
    text, by_ai = daily_report.summarize(facts)
    return render(request, "ambulance/report.html", {"facts": facts, "text": text, "by_ai": by_ai})


def manifest(request):
    return JsonResponse({
        "id": "/103/", "name": "Qabul AI — 103", "short_name": "103 AI", "start_url": "/103/", "scope": "/",
        "display": "standalone", "orientation": "portrait", "background_color": "#b3261e", "theme_color": "#b3261e",
        "icons": [{"src": "/ilova-ikonka/103-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"}, {"src": "/ilova-ikonka/103-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}, {"src": "/ilova-ikonka/103-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }, content_type="application/manifest+json")


ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="112"
fill="#b3261e"/><text x="256" y="330" font-family="Arial,sans-serif" font-size="210" font-weight="700"
text-anchor="middle" fill="#fff">103</text></svg>"""


def icon(request):
    from django.http import HttpResponse
    return HttpResponse(ICON_SVG, content_type="image/svg+xml")
