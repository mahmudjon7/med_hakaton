"""Panelning yangi bo'limlari: brauzer kengaytmasi (kalit + yuklab olish), AI kunlik hisobot, mobil o'rnatish.

Shifokor faqat o'zini, klinika admini esa hamma shifokorlarini ko'radi (panel.views dagi querysetlar orqali).
"""
import datetime as dt
import io
import re
import secrets
import zipfile
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import ClinicStaff, ExtensionKey
from core.services import daily_report
from core.services.text_ai import provider_label
from core.views import _rate_limited

from .views import _doctors, clinic_required, suggested_username

EXT_DIR = Path(settings.BASE_DIR) / "desktop" / "extension"
EXT_KEY_SESSION = "ext_key"


def backend_url(request):
    """Markaziy backend manzili: kengaytma, desktop va telefon shu yerga ulanadi (klinika subdomeniga emas)."""
    return settings.BACKEND_URL or request.build_absolute_uri("/").rstrip("/")


def _ensure_account(request, doctor):
    """Kalit shifokorni panel akkaunti orqali taniydi: akkaunt bo'lmasa — parolsiz (faqat kalit bilan) ochiladi."""
    staff = ClinicStaff.objects.filter(doctor=doctor).select_related("user").first()
    if staff is not None:
        return staff
    User = get_user_model()
    username = suggested_username(doctor)
    while User.objects.filter(username=username).exists():
        username = f"{suggested_username(doctor)}_{secrets.randbelow(900) + 100}"
    user = User.objects.create_user(username=username)
    user.set_unusable_password()  # panelga parol bilan kira olmaydi; admin «Kirish» bo'limida parol berishi mumkin
    user.save()
    return ClinicStaff.objects.create(user=user, clinic=request.clinic, role=ClinicStaff.DOCTOR, doctor=doctor)


@clinic_required
def extension(request):
    """🧩 Kengaytma: o'rnatish yo'riqnomasi, kalit olish; admin — har shifokor uchun."""
    doctors = _doctors(request).filter(active=True).select_related("specialty").order_by("full_name")
    shown = request.session.pop(EXT_KEY_SESSION, None)
    return render(request, "panel/extension.html", {
        "doctors": doctors, "shown": shown, "ttl": ExtensionKey.TTL_HOURS,
        "server": backend_url(request),
    })


@clinic_required
@require_POST
def extension_key(request, pk):
    doctor = get_object_or_404(_doctors(request), pk=pk, active=True)
    _ensure_account(request, doctor)
    key = ExtensionKey.issue(doctor)
    request.session[EXT_KEY_SESSION] = {"doctor": doctor.pk, "name": doctor.full_name, "code": key.code,
                                        "expires": timezone.localtime(key.expires_at).strftime("%d.%m %H:%M")}
    messages.success(request, f"{doctor.full_name} uchun kalit tayyor — kengaytmaga kiriting.")
    return redirect(reverse("panel:extension") + "#kalit")


@clinic_required
def extension_zip(request):
    """Kengaytma papkasi zip: server manzili shu saytga qo'yiladi (shifokor hech narsa sozlamaydi)."""
    if not EXT_DIR.is_dir():
        raise Http404
    origin = backend_url(request)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(EXT_DIR.rglob("*")):
            if not f.is_file():
                continue
            data = f.read_bytes()
            if f.name == "panel.js":
                data = re.sub(rb'const DEFAULT_SERVER = "[^"]*";',
                              f'const DEFAULT_SERVER = "{origin}";'.encode(), data, count=1)
            z.writestr("qabul-ai-kengaytma/" + f.relative_to(EXT_DIR).as_posix(), data)
    resp = HttpResponse(buf.getvalue(), content_type="application/zip")
    resp["Content-Disposition"] = 'attachment; filename="qabul-ai-kengaytma.zip"'
    return resp


def _day(request):
    try:
        day = dt.date.fromisoformat(request.GET.get("kun") or request.POST.get("kun") or "")
    except ValueError:
        day = timezone.localdate()
    return min(day, timezone.localdate())


def _facts(request, day):
    if request.doctor is not None:
        return daily_report.doctor_facts(request.doctor, day)
    return daily_report.clinic_facts(request.clinic, day)


@clinic_required
def daily(request):
    """🤖 AI kunlik hisobot: raqamlar kodda, AI ularni og'zaki aytadi (🔊 ovoz chiqarib o'qish ham bor)."""
    day = _day(request)
    facts = _facts(request, day)
    text, by_ai = daily_report.summarize(facts)
    today = timezone.localdate()
    return render(request, "panel/daily.html", {
        "facts": facts, "text": text, "by_ai": by_ai, "day": day, "today": today,
        "prev": day - dt.timedelta(days=1), "next": day + dt.timedelta(days=1) if day < today else None,
        "provider": provider_label(),
    })


@clinic_required
@require_POST
def daily_ask(request):
    question = (request.POST.get("q") or "").strip()
    if not question:
        return JsonResponse({"error": "Savolni yozing."}, status=400)
    if _rate_limited(f"daily_ask:{request.user.pk}"):
        return JsonResponse({"error": "Juda ko'p savol. Bir daqiqadan keyin."}, status=429)
    text, by_ai = daily_report.summarize(_facts(request, _day(request)), question=question)
    return JsonResponse({"ok": True, "answer": text, "ai": by_ai})


def manifest(request):
    """Telefon/kompyuterda panelni ilova sifatida o'rnatish (PWA)."""
    icon = reverse("panel:icon")
    return JsonResponse({
        "id": "/panel/", "name": "Qabul AI — panel", "short_name": "Qabul AI", "start_url": reverse("panel:dashboard"),
        "scope": "/", "display": "standalone", "background_color": "#f3f5f7", "theme_color": "#0f7b6c",
        "icons": [{"src": "/ilova-ikonka/panel-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"}, {"src": "/ilova-ikonka/panel-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}, {"src": "/ilova-ikonka/panel-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }, content_type="application/manifest+json")


ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="112"
fill="#0f7b6c"/><path d="M216 120h80v96h96v80h-96v96h-80v-96h-96v-80h96z" fill="#fff"/></svg>"""


def icon(request):
    return HttpResponse(ICON_SVG, content_type="image/svg+xml")
