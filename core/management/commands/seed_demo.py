"""Demo ma'lumotlar: 3 mutaxassislik, 3 shifokor, 7 ish kuni slotlari, soxta bemorlar.

Faqat SOXTA ma'lumot. Qayta ishga tushirilsa, demo jadval qaytadan yaratiladi.
"""
import datetime as dt
import random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import Booking, Doctor, Slot, Specialty
from core.services.scheduling import WORKDAYS, working_times

SPECIALTIES = [
    ("Terapevt", "Dr. Aliyev Botir (demo)",
     "- Pasport yoki ID karta\n- Oldingi tahlil natijalari (bo'lsa)\n- Ichayotgan dorilar ro'yxati (bo'lsa)"),
    ("Kardiolog", "Dr. Karimova Nodira (demo)",
     "- Pasport yoki ID karta\n- EKG natijasi (bo'lsa)\n- Oldingi kardiolog xulosalari (bo'lsa)\n- Qon bosimi kundaligi (bo'lsa)"),
    ("Tish shifokori", "Dr. Rahimov Sardor (demo)",
     "- Pasport yoki ID karta\n- Oldingi rentgen surati (bo'lsa)"),
]

FAKE_PATIENTS = [
    "Test Bemor 1", "Test Bemor 2", "Demo Aziza", "Demo Jasur", "Demo Malika",
    "Demo Otabek", "Demo Dilnoza", "Demo Sherzod", "Demo Kamola", "Demo Rustam",
]


def next_workdays(start, count):
    days, d = [], start
    while len(days) < count:
        if d.weekday() in WORKDAYS:
            days.append(d)
        d += dt.timedelta(days=1)
    return days


class Command(BaseCommand):
    help = "Demo klinika jadvalini soxta ma'lumotlar bilan to'ldiradi"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--seed", type=int, default=42)

    @transaction.atomic
    def handle(self, *args, days, seed, **opts):
        rng = random.Random(seed)
        Booking.objects.all().delete()
        Slot.objects.all().delete()

        doctors = []
        for name, doctor_name, docs in SPECIALTIES:
            spec, _ = Specialty.objects.update_or_create(name=name, defaults={"required_docs": docs})
            doctor, _ = Doctor.objects.update_or_create(
                full_name=doctor_name, defaults={"specialty": spec, "active": True}
            )
            doctors.append(doctor)

        today = timezone.localdate()
        workdays = next_workdays(today, days)
        full_day = workdays[2] if len(workdays) > 2 else workdays[-1]  # terapevt uchun to'liq band kun
        times = working_times()

        slots_created = bookings_created = 0
        for day in workdays:
            for doctor in doctors:
                for t in times:
                    slot = Slot.objects.create(doctor=doctor, date=day, start_time=t)
                    slots_created += 1
                    fully_booked = doctor == doctors[0] and day == full_day
                    if fully_booked or rng.random() < 0.25:
                        slot.status = Slot.BOOKED
                        slot.save(update_fields=["status"])
                        Booking.objects.create(
                            slot=slot,
                            patient_name=rng.choice(FAKE_PATIENTS),
                            phone=f"+99890{rng.randint(1000000, 9999999)}",
                            channel=rng.choice(["telegram", "web"]),
                        )
                        bookings_created += 1

        self.stdout.write(self.style.SUCCESS(
            f"Tayyor: {len(doctors)} shifokor, {slots_created} slot, {bookings_created} demo qabul. "
            f"Terapevt uchun to'liq band kun: {full_day.isoformat()}"
        ))
