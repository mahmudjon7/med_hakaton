"""Hakamlar uchun tayyorlash: Demo klinika (soxta ma'lumot) va alohida test akkauntlari.

  python manage.py prepare_demo                 # demo klinika + klinika admini "hakam"
  python manage.py prepare_demo --owner         # + platforma (Super panel) test akkaunti "hakam_platforma"
  JURY_PASSWORD=... python manage.py prepare_demo   # parolni o'zingiz bering (aks holda yaratiladi va bir marta chiqadi)

Qayta ishga tushirish xavfsiz: mavjud demo klinikaning qabullarini o'chirmaydi (faqat birinchi marta to'ldiradi).
"""
import datetime as dt
import os
import secrets

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Clinic, ClinicStaff, Doctor
from core.management.commands.seed_demo import DEMO_SLUG


class Command(BaseCommand):
    help = "Demo klinika va hakamlar uchun test akkauntlarini tayyorlaydi"

    def add_arguments(self, parser):
        parser.add_argument("--owner", action="store_true", help="Super panel uchun test akkaunti ham yaratilsin")
        parser.add_argument("--username", default="hakam")

    def handle(self, *args, owner, username, **opts):
        clinic = Clinic.objects.filter(slug=DEMO_SLUG).first()
        if clinic is None or not Doctor.objects.filter(specialty__clinic=clinic).exists():
            call_command("seed_demo", "--force")
            clinic = Clinic.objects.get(slug=DEMO_SLUG)
        clinic.name = clinic.name or "Demo klinika"
        clinic.address = clinic.address or "Toshkent sh., Chilonzor tumani (demo manzil)"
        clinic.phone = clinic.phone or "+998 71 000 00 00 (demo)"
        clinic.active = True
        if not clinic.paid_until or clinic.paid_until < timezone.localdate() + dt.timedelta(days=30):
            clinic.paid_until = timezone.localdate() + dt.timedelta(days=60)
        clinic.monthly_price = clinic.monthly_price or 1_200_000
        clinic.save()

        password = os.getenv("JURY_PASSWORD") or secrets.token_urlsafe(9)
        User = get_user_model()
        user, _ = User.objects.get_or_create(username=username)
        user.is_staff = user.is_superuser = False
        user.is_active = True
        user.set_password(password)
        user.save()
        ClinicStaff.objects.update_or_create(user=user, defaults={"clinic": clinic, "role": ClinicStaff.ADMIN,
                                                                 "doctor": None})
        lines = [f"Klinika paneli: login={username} parol={password}  (klinika: {clinic.name})"]

        # Hakam shifokor sifatida ham sinasin: shifokor paneli, AI-kotib va botga ulanish kaliti
        doctor = Doctor.objects.filter(specialty__clinic=clinic, active=True).order_by("id").first()
        if doctor is not None:
            d, _ = User.objects.get_or_create(username=f"{username}_shifokor")
            d.is_staff = d.is_superuser = False
            d.is_active = True
            d.set_password(password)
            d.save()
            ClinicStaff.objects.filter(doctor=doctor).exclude(user=d).delete()  # bitta shifokorga bitta akkaunt
            ClinicStaff.objects.update_or_create(user=d, defaults={"clinic": clinic, "role": ClinicStaff.DOCTOR,
                                                                  "doctor": doctor})
            lines.append(f"Shifokor:       login={d.username} parol={password}  ({doctor.full_name})")

        if owner:
            o, _ = User.objects.get_or_create(username=f"{username}_platforma")
            o.is_staff = o.is_superuser = True
            o.is_active = True
            o.set_password(password)
            o.save()
            ClinicStaff.objects.filter(user=o).delete()
            lines.append(f"Super panel:    login={o.username} parol={password}")

        self.stdout.write(self.style.SUCCESS("Demo tayyor. Bemorlar sayti: /k/%s/" % clinic.slug))
        for line in lines:
            self.stdout.write(line)
        self.stdout.write("Parolni faqat hakamlar formasiga yozing; repoga yozmang.")
