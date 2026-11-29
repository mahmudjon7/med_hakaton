"""Platforma egasining paneli: klinikalarni qo'shish, obuna, bot, klinika adminlari."""
import calendar
import secrets
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.demo import MAIN_DEMO_SLUG, is_readonly_demo, lock_secrets

from core.models import Booking, Clinic, ClinicStaff, Doctor, OtherHospital
from panel.views import SESSION_CLINIC

from .forms import ClinicAdminForm, ClinicForm, OtherHospitalForm


def superuser_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse("panel:login"))
        if not request.user.is_superuser:
            messages.error(request, (
                f"Super panel (klinika qo'shish, obuna, boshqa shifoxonalar) faqat platforma egasi uchun. "
                f"Siz «{request.user.get_username()}» — klinika xodimi sifatida kirgansiz. "
                "Super panelga o'tish uchun «Chiqish»ni bosib, platforma egasi akkaunti bilan kiring."))
            return redirect("panel:dashboard")
        return view(request, *args, **kwargs)
    return wrapper


def _add_month(d):
    m = d.month % 12 + 1
    y = d.year + (d.month == 12)
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def _new_password():
    return secrets.token_urlsafe(9)


def _create_admin(clinic, username):
    password = _new_password()
    user = get_user_model().objects.create_user(username=username, password=password)
    ClinicStaff.objects.create(user=user, clinic=clinic)
    return password


@superuser_required
def clinics(request):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    items = list(
        Clinic.objects.annotate(
            doctors_n=Count("specialties__doctors", filter=Q(specialties__doctors__active=True), distinct=True),
        ).prefetch_related("staff__user").order_by("-active", "name")
    )
    month_counts = dict(
        Booking.objects.filter(created_at__date__gte=month_start)
        .values_list("slot__doctor__specialty__clinic").annotate(n=Count("id")).values_list(
            "slot__doctor__specialty__clinic", "n")
    )
    for c in items:
        c.bookings_month = month_counts.get(c.id, 0)
    working = [c for c in items if c.service_ok]
    stats = {
        "clinics": len(items),
        "working": len(working),
        "expiring": sum(1 for c in working if c.days_left is not None and c.days_left <= 7),
        "revenue": sum(c.monthly_price or 0 for c in working if c.paid_until),
        "bookings_month": sum(month_counts.values()),
    }
    return render(request, "superpanel/clinics.html", {"clinics": items, "stats": stats, "today": today})


@superuser_required
def clinic_new(request):
    form = lock_secrets(request, ClinicForm(request.POST or None))
    admin_form = ClinicAdminForm(request.POST or None, prefix="admin")
    if request.method == "POST" and form.is_valid() and admin_form.is_valid():
        with transaction.atomic():
            clinic = form.save()
            password = _create_admin(clinic, admin_form.cleaned_data["username"])
        messages.success(request, f"«{clinic.name}» qo'shildi.")
        request.session["new_credentials"] = {
            "clinic": clinic.name, "username": admin_form.cleaned_data["username"], "password": password}
        return redirect("super:clinic_detail", pk=clinic.pk)
    return render(request, "superpanel/clinic_form.html", {"form": form, "admin_form": admin_form, "clinic": None})


@superuser_required
def clinic_detail(request, pk):
    clinic = get_object_or_404(Clinic, pk=pk)
    form = lock_secrets(request, ClinicForm(request.POST or None, instance=clinic), clinic)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saqlandi.")
        return redirect("super:clinic_detail", pk=pk)
    today = timezone.localdate()
    stats = {
        "doctors": Doctor.objects.filter(specialty__clinic=clinic, active=True).count(),
        "bookings_total": Booking.objects.filter(slot__doctor__specialty__clinic=clinic).count(),
        "bookings_month": Booking.objects.filter(slot__doctor__specialty__clinic=clinic,
                                                 created_at__date__gte=today.replace(day=1)).count(),
        "conversations": clinic.conversations.count(),
    }
    creds = request.session.pop("new_credentials", None)
    return render(request, "superpanel/clinic_detail.html", {
        "clinic": clinic, "form": form, "stats": stats, "creds": creds,
        "admins": clinic.staff.select_related("user"), "admin_form": ClinicAdminForm(prefix="admin"),
        "chat_url": request.build_absolute_uri(reverse("clinic_chat_page", args=[clinic.slug])),
        "site_url": request.build_absolute_uri(reverse("public:clinic", args=[clinic.slug])),
        "subdomain_url": f"https://{clinic.slug}.{settings.BASE_DOMAIN}/" if settings.BASE_DOMAIN else "",
    })


@superuser_required
@require_POST
def clinic_extend(request, pk):
    clinic = get_object_or_404(Clinic, pk=pk)
    base = max(clinic.paid_until or timezone.localdate(), timezone.localdate())
    clinic.paid_until = _add_month(base)
    clinic.save(update_fields=["paid_until"])
    messages.success(request, f"«{clinic.name}» obunasi {clinic.paid_until:%d.%m.%Y} gacha uzaytirildi.")
    nxt = request.POST.get("next") or ""
    return redirect(nxt if nxt.startswith("/super/") else "super:clinics")


@superuser_required
@require_POST
def clinic_toggle(request, pk):
    clinic = get_object_or_404(Clinic, pk=pk)
    if is_readonly_demo(request) and clinic.slug == MAIN_DEMO_SLUG:
        messages.error(request, "Asosiy demo klinikani demo rejimda to'xtatib bo'lmaydi — hakamlar uni sinayapti. "
                                "Boshqa klinikada sinab ko'ring.")
        return redirect("super:clinic_detail", pk=pk)
    clinic.active = not clinic.active
    clinic.save(update_fields=["active"])
    messages.info(request, f"«{clinic.name}» {'yoqildi' if clinic.active else 'to‘xtatildi — bot bemorlarni yozmaydi'}.")
    nxt = request.POST.get("next") or ""
    return redirect(nxt if nxt.startswith("/super/") else "super:clinics")


@superuser_required
@require_POST
def clinic_enter(request, pk):
    clinic = get_object_or_404(Clinic, pk=pk)
    request.session[SESSION_CLINIC] = clinic.id
    return redirect("panel:dashboard")


@superuser_required
@require_POST
def admin_add(request, pk):
    clinic = get_object_or_404(Clinic, pk=pk)
    form = ClinicAdminForm(request.POST, prefix="admin")
    if form.is_valid():
        password = _create_admin(clinic, form.cleaned_data["username"])
        request.session["new_credentials"] = {
            "clinic": clinic.name, "username": form.cleaned_data["username"], "password": password}
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("super:clinic_detail", pk=pk)


@superuser_required
@require_POST
def admin_reset(request, pk, staff_id):
    staff = get_object_or_404(ClinicStaff.objects.select_related("user", "clinic"), pk=staff_id, clinic_id=pk)
    password = _new_password()
    staff.user.set_password(password)
    staff.user.is_active = True
    staff.user.save()
    request.session["new_credentials"] = {
        "clinic": staff.clinic.name, "username": staff.user.username, "password": password}
    return redirect("super:clinic_detail", pk=pk)


@superuser_required
@require_POST
def admin_remove(request, pk, staff_id):
    staff = get_object_or_404(ClinicStaff.objects.select_related("user"), pk=staff_id, clinic_id=pk)
    username = staff.user.username
    staff.user.delete()
    messages.success(request, f"{username} o'chirildi — endi panelga kira olmaydi.")
    return redirect("super:clinic_detail", pk=pk)


# --- Biz bilan ishlamaydigan shifoxonalar (saytdagi AI "bunday shifoxonalar ham bor" deb aytadi) ---

@superuser_required
def others(request):
    items = OtherHospital.objects.order_by("-active", "name")
    return render(request, "superpanel/others.html", {"items": items})


@superuser_required
def other_edit(request, pk=None):
    obj = get_object_or_404(OtherHospital, pk=pk) if pk else None
    form = OtherHospitalForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, f"«{saved.name}» saqlandi.")
        return redirect("super:others")
    return render(request, "superpanel/other_form.html", {"form": form, "obj": obj})


@superuser_required
@require_POST
def other_delete(request, pk):
    obj = get_object_or_404(OtherHospital, pk=pk)
    name = obj.name
    obj.delete()
    messages.success(request, f"«{name}» ro'yxatdan o'chirildi.")
    return redirect("super:others")
