"""Klinika subdomeni: <slug>.<BASE_DOMAIN> -> shu klinikaning sayti va admin paneli.

  byteforce-team.uz            — asosiy sayt (landing, AI yordamchi)
  klinika-1.byteforce-team.uz  — "klinika-1" sayti (AI faqat unga yozadi), /admin — uning paneli

BASE_DOMAIN bo'sh bo'lsa (lokal ishlash) — hech narsa qilmaydi. Noma'lum subdomen -> 404.
"""
from django.conf import settings
from django.http import Http404

# Klinika slugi sifatida ishlatib bo'lmaydigan subdomenlar (asosiy saytga tegishli)
RESERVED_SUBDOMAINS = {"www", "qabul", "admin", "api", "panel", "super", "mail", "static", "bot"}


def clinic_slug_from_host(host, base=None):
    """'klinika-1.byteforce-team.uz' -> 'klinika-1'; asosiy domen yoki band nom -> None."""
    base = (base if base is not None else settings.BASE_DOMAIN).lower().strip(".")
    host = (host or "").split(":")[0].lower().strip(".")
    if not base or not host.endswith("." + base):
        return None
    sub = host[: -len(base) - 1]
    if not sub or "." in sub or sub in RESERVED_SUBDOMAINS:
        return None
    return sub


class ClinicSubdomainMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from core.models import Clinic

        request.host_clinic = None
        slug = clinic_slug_from_host(request.get_host())
        if slug is not None:
            request.host_clinic = Clinic.objects.filter(slug=slug).first()
            if request.host_clinic is None:
                raise Http404("Bunday klinika yo'q")
        return self.get_response(request)
