from django.conf import settings
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from core.models import Clinic

from .api import clinic_catalog, public_clinics


@require_GET
@ensure_csrf_cookie
def home(request):
    """Landing: hero karusel + 2 ta karta (Qabul AI va AI-kotib). Klinika subdomenida — shu klinikaning sayti."""
    if getattr(request, "host_clinic", None) is not None:
        return clinic_page(request, request.host_clinic.slug)
    return render(request, "public/landing.html", {"demo_open": settings.DEMO_OPEN})


@require_GET
def ai_chat(request):
    if getattr(request, "host_clinic", None) is not None:
        return redirect("/")  # klinika subdomenida AI chat — shu klinikaniki (bosh sahifada)
    """AI yordamchi: manzil so'rab eng yaqin klinikaga yo'naltiradi va yozadi (ChatGPT kabi to'liq ekran)."""
    return render(request, "public/home.html", {"clinics": public_clinics()})


@require_GET
@ensure_csrf_cookie
def clinic_page(request, slug):
    clinic = get_object_or_404(Clinic, slug=slug)
    catalog = clinic_catalog(clinic) if clinic.service_ok else []
    if request.GET.get("usul") == "forma":
        return render(request, "public/clinic_form.html", {"clinic": clinic, "catalog": catalog})
    if not clinic.service_ok or not catalog:
        # xizmat to'xtatilgan yoki shifokor yo'q — tushuntirish sahifasi (chat emas)
        return render(request, "public/clinic.html", {"clinic": clinic, "catalog": catalog})
    # Klinika sahifasi = faqat AI chat (bosh sahifa bilan bir xil dizayn), AI faqat shu klinikaga yozadi
    return render(request, "public/home.html", {"clinic": clinic})


@require_GET
def privacy(request):
    """Maxfiylik siyosati: Chrome Web Store (kengaytma) va mobil ilova uchun ochiq sahifa."""
    import os
    return render(request, "public/maxfiylik.html", {
        "contact": os.getenv("PRIVACY_CONTACT", "").strip(), "updated": "14.12.2026"})


def test_karta(request):
    """Hakamlar uchun sinov: DMED formasiga o'xshash maydonlar (haqiqiy tizim emas, hech narsa yuborilmaydi)."""
    return render(request, "public/test_karta.html")
