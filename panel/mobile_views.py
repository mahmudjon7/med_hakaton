"""Telefonga o'rnatish: kompyuterdagi panelda QR kod -> telefon skanerlaydi -> shifokor o'zi kiradi ->
ilova (PWA) bosh ekranga o'rnatiladi. Klinika shifokori — panel, 103 brigadasi — /103/ ilovasi.
"""
import segno
from django.contrib import messages
from django.contrib.auth import login
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import Clinic, ClinicStaff, ExtensionKey
from core.services.icons import app_icon
from core.views import _rate_limited

from .ai_views import _ensure_account, backend_url
from .views import _doctors, clinic_required

PHONE_SESSION = "phone_qr"


def _app_of(staff):
    """(nomi, boshlanish manzili, manifest, ikonka turi) — xodim qaysi ilovaga kiradi."""
    if staff.clinic.kind == Clinic.AMBULANCE:
        return "103 brigada ilovasi", reverse("ambulance:home"), reverse("ambulance:manifest"), "103"
    return "Qabul AI — shifokor paneli", reverse("panel:dashboard"), reverse("panel:manifest"), "panel"


@clinic_required
def phone(request):
    """📱 Telefonga o'rnatish: shifokor o'ziga, admin har shifokorga QR kod chiqaradi."""
    doctors = _doctors(request).filter(active=True).select_related("specialty").order_by("full_name")
    shown = request.session.pop(PHONE_SESSION, None)
    qr_svg = ""
    if shown:
        url = backend_url(request) + reverse("mobile_enter", args=[shown["code"]])
        shown["url"] = url
        qr_svg = segno.make(url, error="m").svg_inline(scale=7, border=2, dark="#111")
    return render(request, "panel/phone.html", {"doctors": doctors, "shown": shown, "qr_svg": qr_svg,
                                                "ttl": ExtensionKey.MOBILE_TTL_MINUTES})


@clinic_required
@require_POST
def phone_qr(request, pk):
    doctor = get_object_or_404(_doctors(request), pk=pk, active=True)
    _ensure_account(request, doctor)
    key = ExtensionKey.issue(doctor, purpose=ExtensionKey.MOBILE)
    request.session[PHONE_SESSION] = {"name": doctor.full_name, "code": key.code,
                                      "expires": timezone.localtime(key.expires_at).strftime("%H:%M")}
    return redirect(reverse("panel:phone") + "#qr")


def mobile_enter(request, code):
    """QR kod shu manzilni ochadi: kalit bir marta ishlatiladi, telefon 30 kun eslab qoladi."""
    if _rate_limited(f"mobile_enter:{request.META.get('REMOTE_ADDR', '?')}"):
        return render(request, "panel/mobile_install.html", {"error": "Juda ko'p urinish. Bir daqiqadan keyin."},
                      status=429)
    norm = ExtensionKey.normalize(code)
    key = ExtensionKey.objects.filter(code=norm, purpose=ExtensionKey.MOBILE).select_related("doctor").first() \
        if norm else None
    staff = ClinicStaff.objects.filter(doctor=key.doctor).select_related("user", "clinic").first() if key else None
    if key is None or not key.valid or staff is None or not staff.user.is_active or not key.doctor.active:
        return render(request, "panel/mobile_install.html", {
            "error": "QR kod eskirgan yoki ishlatilgan. Kompyuterdagi panelda «📱 Telefonga o'rnatish» → yangi QR kod."},
            status=410)
    key.used_at = timezone.now()
    key.save(update_fields=["used_at"])
    login(request, staff.user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(60 * 60 * 24 * 30)
    return redirect("mobile_install")


def mobile_install(request):
    staff = getattr(request.user, "clinic_staff", None) if request.user.is_authenticated else None
    if staff is None:
        return redirect("panel:login")
    name, start, manifest, kind = _app_of(staff)
    return render(request, "panel/mobile_install.html", {"app_name": name, "start": start, "manifest": manifest,
                                                         "icon_kind": kind, "staff": staff})


def icon_png(request, kind, size):
    if kind not in ("panel", "103") or size not in (180, 192, 512):
        raise Http404
    resp = HttpResponse(app_icon(kind, size), content_type="image/png")
    resp["Cache-Control"] = "public, max-age=604800"
    return resp


SW_JS = """// Qabul AI: ilovani o'rnatish uchun. Hech narsani keshlamaydi — tibbiy ma'lumot telefonda saqlanmaydi.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});
"""


def service_worker(request):
    resp = HttpResponse(SW_JS, content_type="application/javascript")
    resp["Cache-Control"] = "no-cache"
    return resp
