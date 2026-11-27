"""Klinika paneli: bugungi qabullar, shifokorlar va ularning jadvali, mutaxassisliklar."""
import datetime as dt

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Count, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.exports import bookings_csv_response
from core.models import WEEKDAY_CHOICES, Booking, Doctor, Slot, Specialty
from core.services import scheduling

from .forms import DoctorForm, SpecialtyForm

staff_required = user_passes_test(lambda u: u.is_active and u.is_staff, login_url="panel:login")
WEEKDAYS = dict(WEEKDAY_CHOICES)


def _date_param(request, key="date"):
    try:
        return dt.date.fromisoformat(request.GET.get(key, ""))
    except ValueError:
        return timezone.localdate()


def _day_label(d):
    return f"{d.strftime('%d.%m.%Y')}, {WEEKDAYS[str(d.weekday())].lower()}"


@staff_required
def dashboard(request):
    day = _date_param(request)
    doctor_id = request.GET.get("doctor") or ""
    bookings = (
        Booking.objects.filter(slot__date=day, status=Booking.ACTIVE)
        .select_related("slot__doctor__specialty")
        .order_by("slot__start_time", "slot__doctor__full_name")
    )
    if doctor_id.isdigit():
        bookings = bookings.filter(slot__doctor_id=int(doctor_id))
    today = timezone.localdate()
    for d in Doctor.objects.filter(active=True):
        scheduling.ensure_schedule(d, max(day, today + dt.timedelta(days=scheduling.SCHEDULE_DAYS_AHEAD - 1)))
    now = scheduling.local_now()
    free_today = [
        s for s in Slot.objects.filter(date=day, status=Slot.FREE).select_related("doctor")
        if scheduling.slot_is_valid(s) and (day > today or (day == today and s.start_time > now.time()))
    ]
    stats = {
        "bookings": bookings.count(),
        "free": len(free_today),
        "created_today": Booking.objects.filter(created_at__date=today).count(),
        "upcoming": Booking.objects.filter(status=Booking.ACTIVE, slot__date__gte=today).count(),
    }
    recent = Booking.objects.select_related("slot__doctor__specialty").order_by("-created_at")[:8]
    return render(request, "panel/dashboard.html", {
        "day": day, "day_label": _day_label(day), "today": today,
        "prev": day - dt.timedelta(days=1), "next": day + dt.timedelta(days=1),
        "bookings": bookings, "stats": stats, "recent": recent,
        "doctors": Doctor.objects.filter(active=True), "doctor_id": doctor_id,
    })


@staff_required
def live_stamp(request):
    """Panel har necha soniyada so'raydi: qabullar o'zgargan bo'lsa, sahifa yangilanadi."""
    agg = Booking.objects.aggregate(
        last=Max("id"),
        active=Count("id", filter=Q(status=Booking.ACTIVE)),
        cancelled=Count("id", filter=Q(status=Booking.CANCELLED)),
    )
    blocked = Slot.objects.filter(status=Slot.BLOCKED).count()
    return JsonResponse({"stamp": f"{agg['last']}:{agg['active']}:{agg['cancelled']}:{blocked}", "last_id": agg["last"] or 0})


@staff_required
@require_POST
def booking_cancel(request, pk):
    booking = get_object_or_404(Booking, pk=pk, status=Booking.ACTIVE)
    r = scheduling.cancel_booking(booking_id=booking.id)
    if r["ok"]:
        messages.success(request, f"Qabul bekor qilindi: {booking.patient_name}, {booking.slot.date} {booking.slot.start_time:%H:%M}. Vaqt yana bo'sh.")
    else:
        messages.error(request, "Bu qabulni bekor qilib bo'lmadi (vaqti o'tib ketgan bo'lishi mumkin).")
    return redirect(request.POST.get("next") or "panel:dashboard")


@staff_required
def export_csv(request):
    start = _date_param(request, "from")
    end = _date_param(request, "to")
    qs = Booking.objects.filter(slot__date__range=(min(start, end), max(start, end)))
    return bookings_csv_response(qs)


# --- shifokorlar ---

@staff_required
def doctors(request):
    today = timezone.localdate()
    items = (
        Doctor.objects.select_related("specialty")
        .annotate(upcoming=Count("slots__bookings", filter=Q(
            slots__bookings__status=Booking.ACTIVE, slots__date__gte=today)))
        .order_by("-active", "specialty__name", "full_name")
    )
    return render(request, "panel/doctors.html", {"doctors": items, "has_specialties": Specialty.objects.exists()})


@staff_required
def doctor_form(request, pk=None):
    doctor = get_object_or_404(Doctor, pk=pk) if pk else None
    form = DoctorForm(request.POST or None, instance=doctor)
    if request.method == "POST" and form.is_valid():
        doctor = form.save()
        r = scheduling.rebuild_schedule(doctor)
        new_spec = getattr(form, "created_specialty", None)
        if new_spec:
            messages.info(request, f"Yangi mutaxassislik qo'shildi: {new_spec.name}. Bemor olib kelishi kerak bo'lgan "
                                   "hujjatlarni «Mutaxassisliklar» bo'limida to'ldirishingiz mumkin.")
        messages.success(request, (
            f"{doctor.full_name} saqlandi. Jadval yangilandi: "
            f"{r['created']} ta yangi vaqt, {r['removed']} ta eski bo'sh vaqt olib tashlandi. "
            "Band qilingan qabullar o'zgarmadi."
        ))
        return redirect("panel:doctor_schedule", pk=doctor.pk)
    return render(request, "panel/doctor_form.html", {"form": form, "doctor": doctor})


@staff_required
@require_POST
def doctor_delete(request, pk):
    doctor = get_object_or_404(Doctor, pk=pk)
    if Booking.objects.filter(slot__doctor=doctor).exists():
        upcoming = Booking.objects.filter(
            slot__doctor=doctor, status=Booking.ACTIVE, slot__date__gte=timezone.localdate()).count()
        doctor.active = False
        doctor.save(update_fields=["active"])
        scheduling.rebuild_schedule(doctor)  # faolsiz: kelajakdagi bo'sh vaqtlar olib tashlanadi
        msg = f"{doctor.full_name} ro'yxatdan olib tashlandi (faolsiz). Qabullar tarixi saqlandi."
        if upcoming:
            msg += f" Diqqat: {upcoming} ta oldindan yozilgan bemor bor — ular bilan bog'laning."
            messages.warning(request, msg)
        else:
            messages.success(request, msg)
    else:
        name = doctor.full_name
        doctor.delete()
        messages.success(request, f"{name} o'chirildi.")
    return redirect("panel:doctors")


@staff_required
def doctor_schedule(request, pk):
    doctor = get_object_or_404(Doctor.objects.select_related("specialty"), pk=pk)
    day = _date_param(request)
    today = timezone.localdate()
    scheduling.ensure_schedule(doctor, max(day, today + dt.timedelta(days=13)))
    slots = list(
        Slot.objects.filter(doctor=doctor, date=day).exclude(status=Slot.OFF)
        .prefetch_related("bookings").order_by("start_time")
    )
    now = scheduling.local_now()
    for s in slots:
        s.active_booking = next((b for b in s.bookings.all() if b.status == Booking.ACTIVE), None)
        s.past = dt.datetime.combine(s.date, s.start_time) <= now.replace(tzinfo=None)
    week = []
    counts = {
        r["date"]: r for r in Slot.objects.filter(doctor=doctor, date__range=(today, today + dt.timedelta(days=13)))
        .values("date").annotate(free=Count("id", filter=Q(status=Slot.FREE)),
                                 booked=Count("id", filter=Q(status=Slot.BOOKED)))
    }
    for i in range(14):
        d = today + dt.timedelta(days=i)
        c = counts.get(d, {})
        week.append({"date": d, "wd": WEEKDAYS[str(d.weekday())][:2], "free": c.get("free", 0),
                     "booked": c.get("booked", 0), "works": d.weekday() in doctor.workdays})
    return render(request, "panel/doctor_schedule.html", {
        "doctor": doctor, "day": day, "day_label": _day_label(day), "slots": slots, "week": week,
        "prev": day - dt.timedelta(days=1), "next": day + dt.timedelta(days=1),
        "works_today": day.weekday() in doctor.workdays,
    })


@staff_required
@require_POST
def slot_toggle(request, pk):
    slot = get_object_or_404(Slot, pk=pk)
    if slot.status == Slot.FREE:
        Slot.objects.filter(pk=pk, status=Slot.FREE).update(status=Slot.BLOCKED)
        messages.info(request, f"{slot.start_time:%H:%M} yopildi — bot bu vaqtni taklif qilmaydi.")
    elif slot.status == Slot.BLOCKED:
        Slot.objects.filter(pk=pk, status=Slot.BLOCKED).update(status=Slot.FREE)
        messages.info(request, f"{slot.start_time:%H:%M} qayta ochildi.")
    url = reverse("panel:doctor_schedule", args=[slot.doctor_id])
    return redirect(f"{url}?date={slot.date.isoformat()}")


@staff_required
@require_POST
def doctor_regenerate(request, pk):
    doctor = get_object_or_404(Doctor, pk=pk)
    r = scheduling.rebuild_schedule(doctor)
    messages.success(request, f"Jadval qayta tuzildi: {r['created']} ta yangi vaqt, {r['removed']} ta olib tashlandi.")
    return redirect("panel:doctor_schedule", pk=pk)


# --- mutaxassisliklar ---

@staff_required
def specialties(request):
    items = Specialty.objects.annotate(n=Count("doctors", filter=Q(doctors__active=True)))
    return render(request, "panel/specialties.html", {"specialties": items})


@staff_required
def specialty_form(request, pk=None):
    spec = get_object_or_404(Specialty, pk=pk) if pk else None
    form = SpecialtyForm(request.POST or None, instance=spec)
    if request.method == "POST" and form.is_valid():
        spec = form.save()
        messages.success(request, f"{spec.name} saqlandi.")
        return redirect("panel:specialties")
    return render(request, "panel/specialty_form.html", {"form": form, "spec": spec})


@staff_required
@require_POST
def specialty_delete(request, pk):
    spec = get_object_or_404(Specialty, pk=pk)
    if spec.doctors.exists():
        messages.error(request, f"{spec.name} da shifokorlar bor. Avval ularni boshqa mutaxassislikka o'tkazing yoki o'chiring.")
    else:
        spec.delete()
        messages.success(request, f"{spec.name} o'chirildi.")
    return redirect("panel:specialties")
