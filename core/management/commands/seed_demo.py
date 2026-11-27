"""Demo ma'lumotlar: 3 mutaxassislik, 3 shifokor (har biri o'z jadvali bilan), soxta bemorlar.

Faqat SOXTA ma'lumot. Qayta ishga tushirilsa, demo jadval qaytadan yaratiladi.
"""
import datetime as dt
import random

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Booking, Clinic, Doctor, Slot, Specialty
from core.services.scheduling import generate_slots

# (mutaxassislik, shifokor, bir bemorga daqiqa, hujjatlar)
SPECIALTIES = [
    ("Terapevt", "Dr. Aliyev Botir (demo)", 30,
     "- Pasport yoki ID karta\n- Oldingi tahlil natijalari (bo'lsa)\n- Ichayotgan dorilar ro'yxati (bo'lsa)"),
    ("Kardiolog", "Dr. Karimova Nodira (demo)", 40,
     "- Pasport yoki ID karta\n- EKG natijasi (bo'lsa)\n- Oldingi kardiolog xulosalari (bo'lsa)\n- Qon bosimi kundaligi (bo'lsa)"),
    ("Tish shifokori", "Dr. Rahimov Sardor (demo)", 20,
     "- Pasport yoki ID karta\n- Oldingi rentgen surati (bo'lsa)"),
]

DEMO_SLUG = "demo"

FAKE_PATIENTS = [
    "Test Bemor 1", "Test Bemor 2", "Demo Aziza", "Demo Jasur", "Demo Malika",
    "Demo Otabek", "Demo Dilnoza", "Demo Sherzod", "Demo Kamola", "Demo Rustam",
]


def calendar_days_for_workdays(start, workdays, count):
    """`count` ta ish kunini qamrab oladigan kalendar kunlar soni."""
    n = found = 0
    while found < count:
        if (start + dt.timedelta(days=n)).weekday() in workdays:
            found += 1
        n += 1
    return n


class Command(BaseCommand):
    help = "Demo klinika jadvalini soxta ma'lumotlar bilan to'ldiradi"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7, help="nechta ish kuni")
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--force", action="store_true",
                            help="bot/veb orqali kelgan haqiqiy yozuvlar bo'lsa ham hammasini o'chirish")

    @transaction.atomic
    def handle(self, *args, days, seed, force, **opts):
        # Faqat "Demo klinika" ichida ishlaydi: haqiqiy klinikalarga hech qachon tegmaydi
        clinic, _ = Clinic.objects.get_or_create(
            slug=DEMO_SLUG, defaults={"name": "Demo klinika", "address": "Toshkent sh. (demo manzil)"})
        if clinic.conversations.exists() and not force:
            raise CommandError(
                "Demo klinikada bot/veb-chat orqali kelgan suhbatlar bor — seed_demo uning qabullarini o'chiradi. "
                "Rostdan ham kerak bo'lsa: seed_demo --force"
            )
        rng = random.Random(seed)
        Booking.objects.filter(slot__doctor__specialty__clinic=clinic).delete()
        Slot.objects.filter(doctor__specialty__clinic=clinic).delete()

        today = timezone.localdate()
        doctors = []
        for name, doctor_name, minutes, docs in SPECIALTIES:
            spec, _ = Specialty.objects.update_or_create(clinic=clinic, name=name, defaults={"required_docs": docs})
            doctor, _ = Doctor.objects.update_or_create(
                full_name=doctor_name, specialty__clinic=clinic,
                defaults={"specialty": spec, "active": True, "slot_minutes": minutes},
            )
            doctors.append(doctor)
            generate_slots(doctor, today, calendar_days_for_workdays(today, doctor.workdays, days))

        workdays = sorted({s.date for s in Slot.objects.filter(doctor=doctors[0])})
        full_day = workdays[2] if len(workdays) > 2 else workdays[-1]  # terapevt uchun to'liq band kun

        bookings = 0
        for slot in Slot.objects.filter(doctor__in=doctors).select_related("doctor").order_by("date", "start_time", "doctor_id"):
            if (slot.doctor == doctors[0] and slot.date == full_day) or rng.random() < 0.25:
                slot.status = Slot.BOOKED
                slot.save(update_fields=["status"])
                Booking.objects.create(
                    slot=slot,
                    patient_name=rng.choice(FAKE_PATIENTS),
                    phone=f"+99890{rng.randint(1000000, 9999999)}",
                    channel=rng.choice(["telegram", "web"]),
                )
                bookings += 1

        self.stdout.write(self.style.SUCCESS(
            f"Tayyor: {len(doctors)} shifokor, {Slot.objects.filter(doctor__in=doctors).count()} slot, {bookings} demo qabul. "
            f"Terapevt uchun to'liq band kun: {full_day.isoformat()}"
        ))
