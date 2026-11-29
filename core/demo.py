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
from django.views.decorators.http import require_GET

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


def context(request):
    """Shablonlar uchun: demo rejim yoqiqmi (kirish sahifasida parolsiz tugmalar)."""
    base = settings.BASE_DOMAIN
    root = f"{'https' if request.is_secure() else 'http'}://{base}/" if base else "/"
    ctx = {"demo_open": settings.DEMO_OPEN, "purpose_url": root + "#maqsad"}  # landingdagi "Loyiha maqsadi"
    if settings.DEMO_OPEN:
        # "Hakam bo'lsangiz" tugmasi har sahifadan asosiy saytning demo bo'limiga olib boradi (subdomendan ham)
        ctx["jury_home"] = root + "#demo"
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
