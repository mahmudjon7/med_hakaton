"""Hakamlar uchun ochiq demo: parolsiz, bir bosishda demo akkauntlarga kirish (DEMO_OPEN=1 bo'lganda).

  /demo/klinika/   -> "hakam"           — demo klinika admini
  /demo/shifokor/  -> "hakam_shifokor"  — demo shifokor (AI-kotib)
  /demo/platforma/ -> "hakam_platforma" — super panel, FAQAT KO'RISH (hech narsa o'zgarmaydi, tokenlar ko'rinmaydi)

Faqat shu demo akkauntlarga ta'sir qiladi; haqiqiy klinikalar parol bilan kiradi.
"""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.http import Http404
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET

DEMO_USERS = {"klinika": "hakam", "shifokor": "hakam_shifokor", "platforma": "hakam_platforma"}
DEMO_READONLY = "hakam_platforma"
# Faqat ko'rish rejimida ham ruxsat etilgan POST'lar: chiqish va klinika paneliga kirib ko'rish
READONLY_ALLOWED_POST = ("/panel/logout/",)
READONLY_ALLOWED_PREFIX = ("/super/clinics/",)
READONLY_ALLOWED_SUFFIX = ("/enter/",)


@require_GET
def demo_enter(request, role):
    if not settings.DEMO_OPEN or role not in DEMO_USERS:
        raise Http404
    user = get_user_model().objects.filter(username=DEMO_USERS[role], is_active=True).first()
    if user is None:
        raise Http404("Demo akkaunt tayyorlanmagan (prepare_demo --owner)")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    if role == "platforma":
        messages.info(request, "Demo rejim: super panelni ko'rishingiz mumkin, o'zgartirish o'chirilgan.")
        return redirect("super:clinics")
    if role == "shifokor":
        return redirect("panel:notes")
    return redirect("panel:dashboard")


def is_readonly_demo(request):
    user = getattr(request, "user", None)
    return bool(settings.DEMO_OPEN and user is not None and user.is_authenticated
                and user.get_username() == DEMO_READONLY)


class DemoReadOnlyMiddleware:
    """Demo platforma akkaunti: faqat ko'rish. POST lar to'xtatiladi, Django texnik admini yopiq."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_readonly_demo(request):
            path = request.path
            if path.startswith("/django-admin/"):
                messages.error(request, "Demo rejimda texnik admin yopiq.")
                return redirect("super:clinics")
            allowed = path in READONLY_ALLOWED_POST or (
                path.startswith(READONLY_ALLOWED_PREFIX) and path.endswith(READONLY_ALLOWED_SUFFIX))
            if request.method not in ("GET", "HEAD", "OPTIONS") and not allowed:
                messages.error(request, "Demo rejim: o'zgartirish o'chirilgan (faqat ko'rish).")
                back = request.META.get("HTTP_REFERER", "")
                if not url_has_allowed_host_and_scheme(back, {request.get_host()}, request.is_secure()):
                    back = "super:clinics"
                return redirect(back)
        return self.get_response(request)
