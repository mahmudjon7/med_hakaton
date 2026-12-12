"""Hakamlar uchun ochiq demo: parolsiz, bir bosishda demo akkauntlarga kirish (DEMO_OPEN=1 bo'lganda).

  /demo/klinika/   -> "hakam"           — demo klinika admini
  /demo/shifokor/  -> "hakam_shifokor"  — demo shifokor (AI-kotib)
  /demo/platforma/ -> "hakam_platforma" — super panel: qo'shish/o'zgartirish ishlaydi, lekin bot tokenlari
                      ko'rinmaydi va o'zgarmaydi, asosiy "demo" klinikani o'chirib bo'lmaydi, Django texnik admini yopiq

Faqat shu demo akkauntlarga ta'sir qiladi; haqiqiy klinikalar parol bilan kiradi.
"""
import io
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.views import LoginView
from django.core.management import call_command
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

DEMO_USERS = {"klinika": "hakam", "shifokor": "hakam_shifokor", "platforma": "hakam_platforma"}
DEMO_READONLY = "hakam_platforma"
MAIN_DEMO_SLUG = "demo"  # hakamlar sinaydigan asosiy klinika — demo platforma uni to'xtata olmaydi


@require_GET
def demo_enter(request, role):
    if not settings.DEMO_OPEN or role not in DEMO_USERS:
        raise Http404
    if not demo_healthy(role):
        # Kimdir sinov paytida demo akkauntni o'chirgan/buzgan — boshqa hakamlar uchun darhol tiklanadi
        call_command("prepare_demo", owner=True, stdout=io.StringIO())
    user = get_user_model().objects.filter(username=DEMO_USERS[role], is_active=True).first()
    if user is None:
        raise Http404("Demo akkaunt tayyorlanmagan (prepare_demo --owner)")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    nxt = request.GET.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
        return redirect(nxt)  # eski havola (masalan /super/ yoki /panel/notes/) — o'sha sahifaning o'zi ochiladi
    if role == "platforma":
        messages.info(request, "Demo rejim: klinika qo'shish va o'zgartirishni sinashingiz mumkin. Bot tokenlari "
                               "yashirin; ma'lumotlar har kecha asl holiga qaytadi.")
        return redirect("super:clinics")
    if role == "shifokor":
        return redirect("panel:notes")
    return redirect("panel:dashboard")


@require_GET
def demo_key(request):
    """Hakamlar uchun bir bosishda: demo shifokor sifatida kirish + AI-kotib bot kaliti ("Yozuvlar" sahifasida chiqadi)."""
    from django.utils import timezone

    from core.models import DoctorBotKey
    from panel.views import BOT_KEY_SESSION

    if not settings.DEMO_OPEN:
        raise Http404
    if not demo_healthy("shifokor"):
        call_command("prepare_demo", owner=True, stdout=io.StringIO())
    user = get_user_model().objects.filter(username=DEMO_USERS["shifokor"], is_active=True).first()
    doctor = getattr(getattr(user, "clinic_staff", None), "doctor", None) if user else None
    if doctor is None:
        raise Http404("Demo shifokor tayyorlanmagan (prepare_demo --owner)")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    key = DoctorBotKey.issue(doctor)
    request.session[BOT_KEY_SESSION] = {"doctor": doctor.pk, "code": key.code,
                                        "expires": timezone.localtime(key.expires_at).strftime("%H:%M")}
    return redirect(reverse("panel:notes") + "#bot")


def context(request):
    """Shablonlar uchun: demo rejim yoqiqmi (kirish sahifasida parolsiz tugmalar)."""
    base = settings.BASE_DOMAIN
    root = f"{'https' if request.is_secure() else 'http'}://{base}/" if base else "/"
    ctx = {"demo_open": settings.DEMO_OPEN, "purpose_url": root + "#maqsad"}  # landingdagi "Loyiha maqsadi"
    if settings.DEMO_OPEN:
        # "Hakam bo'lsangiz" tugmasi har sahifadan asosiy saytning demo bo'limiga olib boradi (subdomendan ham)
        ctx["jury_home"] = root + "#demo"
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            # demo akkauntda — panellar tepasida rollar orasida bir bosishda o'tish qatori
            ctx["demo_role"] = {v: k for k, v in DEMO_USERS.items()}.get(user.get_username())
    return ctx


def demo_healthy(role):
    from core.models import ClinicStaff
    user = get_user_model().objects.filter(username=DEMO_USERS[role], is_active=True).first()
    if user is None:
        return False
    if role == "platforma":
        return user.is_superuser
    staff = ClinicStaff.objects.filter(user=user).select_related("clinic", "doctor").first()
    if staff is None or staff.clinic.slug != MAIN_DEMO_SLUG or not staff.clinic.service_ok:
        return False
    if role == "shifokor":
        return staff.role == ClinicStaff.DOCTOR and staff.doctor is not None and staff.doctor.active
    return staff.role == ClinicStaff.ADMIN


def is_readonly_demo(request):
    user = getattr(request, "user", None)
    return bool(settings.DEMO_OPEN and user is not None and user.is_authenticated
                and user.get_username() == DEMO_READONLY)


def lock_secrets(request, form, clinic=None):
    """Demo platforma: bot tokeni sahifaga chiqmaydi va o'zgarmaydi; asosiy demo klinika to'xtatilmaydi."""
    if not is_readonly_demo(request):
        return form
    from django import forms
    f = form.fields["telegram_bot_token"]
    f.disabled = True
    f.widget = forms.PasswordInput(attrs={"autocomplete": "off", "placeholder": "demo rejimda yashirin"})
    f.help_text = "Demo rejimda bot tokeni ko'rsatilmaydi va o'zgartirilmaydi."
    if clinic is not None and clinic.slug == MAIN_DEMO_SLUG:
        for name in ("active", "slug", "paid_until"):
            form.fields[name].disabled = True
            form.fields[name].help_text = "Asosiy demo klinika — hakamlar sinayapti, bu maydon demo rejimda o'zgarmaydi."
    return form


class DemoReadOnlyMiddleware:
    """Demo platforma akkaunti: Django texnik admini yopiq (u yerda tokenlar ochiq ko'rinadi)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_readonly_demo(request) and request.path.startswith("/django-admin/"):
            messages.error(request, "Demo rejimda texnik admin yopiq.")
            return redirect("super:clinics")
        return self.get_response(request)


def role_for_path(path):
    if path.startswith("/super/"):
        return "platforma"
    if path.startswith(("/panel/notes", "/panel/bookings/")):
        return "shifokor"
    return "klinika"


class DemoLoginView(LoginView):
    """Kirish sahifasi. Demo rejimda: "Hakam bo'lsangiz, shu yerga bosing" tugmasi — bosilsa mos demo akkaunt
    bilan so'ralgan sahifa (next) parolsiz ochiladi. Login va parol bilan kirish avvalgidek qoladi."""

    template_name = "panel/login.html"
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        request = self.request
        host_clinic = getattr(request, "host_clinic", None)
        if settings.DEMO_OPEN and (host_clinic is None or host_clinic.slug == MAIN_DEMO_SLUG):
            nxt = request.GET.get("next", "")
            url = reverse("demo_enter", args=[role_for_path(nxt)])
            if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
                url += "?" + urlencode({"next": nxt})
            ctx["jury_url"] = url
        return ctx


DEMO_AUDIO_MAX = 6 * 1024 * 1024   # ~2 daqiqa 16 kHz WAV
DEMO_TEXT_MAX = 6000
DEMO_PER_MIN, DEMO_PER_DAY = 4, 30


def _ip_limited(ip):
    from django.core.cache import cache
    for key, limit, ttl in ((f"dscribe:m:{ip}", DEMO_PER_MIN, 60), (f"dscribe:d:{ip}", DEMO_PER_DAY, 86400)):
        cache.add(key, 0, timeout=ttl)
        try:
            n = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=ttl)
            n = 1
        if n > limit:
            return True
    return False


@require_POST
def demo_scribe(request):
    """Landingdagi "ovoz yozib ko'ring": audio yoki matn -> AI-kotib yozuvi. Hech narsa saqlanmaydi."""
    from django.http import JsonResponse

    from core.services.llm import LLMError
    from panel.views import _audio_mime, _scribe_llm

    if not settings.DEMO_OPEN:
        raise Http404
    if _ip_limited(request.META.get("REMOTE_ADDR", "?")):
        return JsonResponse({"error": "Sinov chegarasi: bir daqiqadan keyin qayta urinib ko'ring."}, status=429)
    audio = request.FILES.get("audio")
    text = (request.POST.get("transcript") or "").strip()
    try:
        if audio is not None:
            mime = _audio_mime(audio)
            if not mime:
                return JsonResponse({"error": "Bu audio formati qo'llab-quvvatlanmaydi (mp3, ogg, m4a, wav)."}, status=400)
            if audio.size > DEMO_AUDIO_MAX:
                return JsonResponse({"error": "Sinov uchun audio 2 daqiqagacha (6 MB gacha) bo'lsin."}, status=400)
            result = _scribe_llm().scribe(audio_bytes=audio.read(), mime_type=mime)
        elif len(text) >= 20:
            result = _scribe_llm().scribe(transcript=text[:DEMO_TEXT_MAX])
        else:
            return JsonResponse({"error": "Ovoz yozing, audio yuklang yoki suhbat matnini kiriting."}, status=400)
    except LLMError:
        return JsonResponse({"error": "AI hozir javob bermadi. Bir daqiqadan keyin qayta urinib ko'ring."}, status=503)
    if not (result.get("transcript") or "").strip():
        return JsonResponse({"error": "Audioda nutq topilmadi. Mikrofonga yaqinroq gapirib qayta yozing."}, status=422)
    result.pop("transcript_raw", None)  # to'liq matn (raqamlar bilan) brauzerga chiqmaydi
    return JsonResponse(result)
