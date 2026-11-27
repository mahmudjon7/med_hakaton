from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from core.models import Clinic

from .api import clinic_catalog, public_clinics


@require_GET
def home(request):
    return render(request, "public/home.html", {"clinics": public_clinics()})


@require_GET
@ensure_csrf_cookie
def clinic_page(request, slug):
    clinic = get_object_or_404(Clinic, slug=slug)
    catalog = clinic_catalog(clinic) if clinic.service_ok else []
    template = "public/clinic_form.html" if request.GET.get("usul") == "forma" else "public/clinic.html"
    return render(request, template, {"clinic": clinic, "catalog": catalog})
