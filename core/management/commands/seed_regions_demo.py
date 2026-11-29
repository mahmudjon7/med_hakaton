"""Har viloyat markazida bittadan DEMO hamkor klinika, har birida 3 ta demo shifokor va 14 kunlik jadval.

  python manage.py seed_regions_demo

Maqsad: hakamlar istalgan viloyatdan ("Samarqandda turaman", "Nukusdaman") yozganda AI eng yaqin hamkor klinikani
topib, haqiqatan qabulga yoza olsin. Hammasi SOXTA va nomida "(demo)" bor — haqiqiy shifoxona nomi ishlatilmaydi.
Qayta ishga tushirish xavfsiz: bor klinika qayta yaratilmaydi (faqat jadval uzaytiriladi).
"""
import datetime as dt

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import Clinic, Doctor, Specialty
from core.services.scheduling import generate_slots

DOCS = "- Pasport yoki ID karta\n- Oldingi tahlil natijalari (bo'lsa)"

# slug qismi, shahar, hudud, lat, lng (viloyat markazi, demo manzil biroz chetda)
REGIONS = [
    ("toshkent-vil", "Chirchiq", "Toshkent viloyati", 41.4689, 69.5822),
    ("andijon", "Andijon", "Andijon viloyati", 40.7821, 72.3442),
    ("buxoro", "Buxoro", "Buxoro viloyati", 39.7747, 64.4286),
    ("fargona", "Farg'ona", "Farg'ona viloyati", 40.3864, 71.7843),
    ("jizzax", "Jizzax", "Jizzax viloyati", 40.1158, 67.8422),
    ("namangan", "Namangan", "Namangan viloyati", 40.9983, 71.6726),
    ("navoiy", "Navoiy", "Navoiy viloyati", 40.0844, 65.3792),
    ("qarshi", "Qarshi", "Qashqadaryo viloyati", 38.8606, 65.7891),
    ("nukus", "Nukus", "Qoraqalpog'iston Respublikasi", 42.4600, 59.6100),
    ("samarqand", "Samarqand", "Samarqand viloyati", 39.6542, 66.9597),
    ("guliston", "Guliston", "Sirdaryo viloyati", 40.4897, 68.7842),
    ("termiz", "Termiz", "Surxondaryo viloyati", 37.2242, 67.2783),
    ("urganch", "Urganch", "Xorazm viloyati", 41.5500, 60.6333),
]
# Har klinikada 3 ta shifokor: terapevt + 2 ta (aylanib turadi), ism va daqiqa
SPECS = ["Terapevt", "Pediatr", "Kardiolog", "Tish shifokori", "Nevrolog", "Ginekolog"]
NAMES = ["Aliyev Sardor", "Karimova Nilufar", "Rahimov Jamshid", "Tursunova Malika", "Yusupov Bekzod",
         "Ismoilova Dildora", "Qodirov Farrux", "Ergasheva Zarina", "Nazarov Otabek", "Sobirova Gulnoza",
         "Xolmatov Aziz", "Raximova Shahnoza", "Mirzayev Ulug'bek"]


class Command(BaseCommand):
    help = "Har viloyatda demo hamkor klinika (3 shifokor bilan)"

    @transaction.atomic
    def handle(self, *args, **opts):
        today = timezone.localdate()
        paid = today + dt.timedelta(days=60)
        for i, (slug, city, region, lat, lng) in enumerate(REGIONS):
            clinic, created = Clinic.objects.get_or_create(slug=f"demo-{slug}", defaults={
                "name": f"{city} Oila klinikasi (demo)", "district": f"{region}, {city} shahri",
                "address": f"{city} shahri, Mustaqillik ko'chasi (demo manzil)", "landmark": "shahar markazi yaqinida",
                "latitude": lat + 0.004, "longitude": lng + 0.004, "phone": f"+998 00 000 {i:02d} 00 (demo)",
                "active": True, "paid_until": paid, "monthly_price": 1_200_000})
            specs = ["Terapevt", SPECS[1 + i % 5], SPECS[1 + (i + 2) % 5]]
            for k, spec_name in enumerate(specs):
                spec, _ = Specialty.objects.get_or_create(clinic=clinic, name=spec_name, defaults={"required_docs": DOCS})
                doc, _ = Doctor.objects.get_or_create(
                    specialty=spec, full_name=f"Dr. {NAMES[(i * 3 + k) % len(NAMES)]} (demo)",
                    defaults={"slot_minutes": (30, 20, 40)[k], "experience_years": 5 + (i + k) % 15,
                              "about": f"{spec_name}. O'zbek va rus tillarida qabul qiladi (demo ma'lumot)."})
                generate_slots(doc, today, 14)
            self.stdout.write(f"{'+ yaratildi' if created else '= bor edi  '}  {clinic.name}: {', '.join(specs)}")
        self.stdout.write(self.style.SUCCESS(f"Tayyor: {len(REGIONS)} ta viloyat, har birida 3 ta demo shifokor."))
