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

from core.models import AIUsage, Booking, Clinic, ClinicStaff, Doctor, OtherHospital, ScribeAudio, VisitNote
from core.services.usage import cost_usd, prices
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
        "revenue": sum(c.monthly_price or 0 for c in working if c.paid_until and c.plan == Clinic.PAID),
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
    clinic.plan = Clinic.PAID  # to'lov keldi: sinovdan oylik obunaga o'tdi
    clinic.save(update_fields=["paid_until", "plan"])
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


@superuser_required
@require_POST
def clinic_trial(request, pk):
    """1 oy bepul sinov: klinika yoqiladi, muddati bugundan 1 oy (keyin «+1 oy to'landi» bilan obunaga o'tadi)."""
    clinic = get_object_or_404(Clinic, pk=pk)
    clinic.plan = Clinic.TRIAL
    clinic.paid_until = _add_month(timezone.localdate())
    clinic.active = True
    clinic.save(update_fields=["plan", "paid_until", "active"])
    messages.success(request, f"«{clinic.name}»ga {clinic.paid_until:%d.%m.%Y} gacha bepul sinov berildi.")
    nxt = request.POST.get("next") or ""
    return redirect(nxt if nxt.startswith("/super/") else "super:clinics")


def _num(request, name, default, lo, hi):
    try:
        return min(max(float(request.GET.get(name, default)), lo), hi)
    except (TypeError, ValueError):
        return default


@superuser_required
def biznes(request):
    """Biznes panel: sinov -> obuna, oylik tushum, AI xarajati (haqiqiy tokenlar), klinika bo'yicha foyda va
    o'z modelimizni o'qitish uchun yig'ilgan ma'lumot."""
    today = timezone.localdate()
    month_start = today.replace(day=1)
    p = prices()
    clinics = list(Clinic.objects.order_by("name"))
    working = [c for c in clinics if c.service_ok]
    trial = [c for c in working if c.plan == Clinic.TRIAL]
    paid = [c for c in working if c.plan == Clinic.PAID and c.paid_until]
    mrr = sum(c.monthly_price or 0 for c in paid)

    month = AIUsage.objects.filter(created_at__date__gte=month_start)
    per = {}
    for u in month.values("clinic_id", "input_tokens", "output_tokens", "audio_seconds"):
        d = per.setdefault(u["clinic_id"], {"n": 0, "in": 0, "out": 0, "sec": 0})
        d["n"] += 1; d["in"] += u["input_tokens"]; d["out"] += u["output_tokens"]; d["sec"] += u["audio_seconds"]
    tot = {"n": 0, "in": 0, "out": 0, "sec": 0}
    for d in per.values():
        for k in tot:
            tot[k] += d[k]
    rate = p["rate"] if p else 0

    def som(usd):  # kurs berilmagan bo'lsa dollarda ko'rsatamiz
        if usd is None:
            return None
        return round(usd * rate) if rate else round(usd, 2)

    rows = []
    for c in clinics:
        d = per.get(c.id, {"n": 0, "in": 0, "out": 0, "sec": 0})
        usd = cost_usd(d["in"], d["out"], d["sec"], p)
        cost = som(usd)
        price = c.monthly_price if c.plan == Clinic.PAID else 0
        rows.append({"c": c, "n": d["n"], "min": round(d["sec"] / 60, 1), "usd": usd, "cost": cost,
                     "margin": (price or 0) - cost if cost is not None else None})
    rows.sort(key=lambda r: (-r["n"], r["c"].name))
    total_usd = cost_usd(tot["in"], tot["out"], tot["sec"], p)
    minutes = tot["sec"] / 60
    usd_per_min = total_usd / minutes if total_usd is not None and minutes >= 1 else None

    # Prognoz: shifokor soni x kunlik qabul x qabul davomiyligi -> oylik AI xarajati (o'lchangan 1 daqiqa narxidan)
    f = {"doctors": _num(request, "doctors", 5, 1, 500), "visits": _num(request, "visits", 20, 1, 200),
         "minutes": _num(request, "minutes", 11, 1, 60), "days": _num(request, "days", 24, 1, 31)}
    f_min = f["doctors"] * f["visits"] * f["minutes"] * f["days"]
    f_usd = f_min * usd_per_min if usd_per_min is not None else None
    forecast = {"minutes": round(f_min), "visits": round(f["doctors"] * f["visits"] * f["days"]),
                "usd": f_usd, "som": som(f_usd)}

    # Shifokor foydasi: DMED'ga ketadigan vaqt bo'shasa, shifokor qo'shimcha bemor qabul qiladi
    g = {"g_doctors": _num(request, "g_doctors", 20, 1, 1000), "g_hours": _num(request, "g_hours", 2, 0.25, 8),
         "g_minutes": _num(request, "g_minutes", 11, 1, 60), "g_price": _num(request, "g_price", 40000, 0, 10**7),
         "g_fee": _num(request, "g_fee", 250000, 0, 10**7), "g_days": _num(request, "g_days", 24, 1, 31)}
    extra_day = int(g["g_hours"] * 60 // g["g_minutes"])  # bo'shagan vaqtga sig'adigan to'liq qabullar
    per_doc_month = extra_day * g["g_price"] * g["g_days"]
    gain = {"extra_day": extra_day, "per_doc_day": extra_day * g["g_price"], "per_doc_month": per_doc_month,
            "per_doc_net": per_doc_month - g["g_fee"], "clinic_month": per_doc_month * g["g_doctors"],
            "clinic_fee": g["g_fee"] * g["g_doctors"], "clinic_net": (per_doc_month - g["g_fee"]) * g["g_doctors"],
            "ratio": round(per_doc_month / g["g_fee"], 1) if g["g_fee"] else None}

    audios = list(ScribeAudio.objects.all())
    data = {
        "audios": len(audios),
        "fixed": sum(1 for a in audios if (a.transcript_fixed or "").strip()),
        "hours": round(sum(AIUsage.objects.values_list("audio_seconds", flat=True)) / 3600, 1),  # AI eshitgan jami audio
        "pairs": VisitNote.objects.filter(status=VisitNote.FINAL).exclude(ai_draft={}).count(),
        "consent_clinics": sum(1 for c in clinics if c.store_audio),
    }
    return render(request, "superpanel/biznes.html", {
        "today": today, "p": p, "cur": "so'm" if rate else "$", "trial": trial, "paid": paid, "mrr": mrr, "rows": rows, "tot": tot,
        "minutes": round(minutes, 1), "total_usd": total_usd, "total_som": som(total_usd), "usd_per_min": usd_per_min,
        "som_per_min": som(usd_per_min), "per_request_som": som(total_usd / tot["n"]) if total_usd is not None and tot["n"] else None,
        "f": f, "forecast": forecast, "data": data, "g": g, "gain": gain,
        "ending": sorted([c for c in trial if c.days_left is not None and c.days_left <= 7], key=lambda c: c.days_left),
    })
