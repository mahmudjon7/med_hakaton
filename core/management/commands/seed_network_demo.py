"""Demo: Toshkentning turli tumanlarida bir nechta SOXTA klinika (bosh sahifadagi AI yo'naltirishini ko'rsatish uchun).

  python manage.py seed_network_demo

Faqat "demo-" bilan boshlanadigan klinikalarni yaratadi; mavjud bo'lsa — tegmaydi (faqat jadvalni uzaytiradi).
"Demo klinika" (slug=demo) bo'lsa va joyi kiritilmagan bo'lsa, unga Chilonzor koordinatasi beriladi.
Haqiqiy klinikalarga hech qachon tegmaydi.
"""
import datetime as dt

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import Clinic, Doctor, OtherHospital, Specialty
from core.services.scheduling import generate_slots

DOCS = "- Pasport yoki ID karta\n- Oldingi tahlil natijalari (bo'lsa)"

# Biz bilan ishlamaydigan shifoxonalar (SOXTA, faqat ma'lumot): nomi, turi, yo'nalishlari, hudud, manzil, mo'ljal,
# telefon, lat, lng
OTHERS = [
    ("12-oilaviy poliklinika (demo)", "oilaviy poliklinika", "Terapevt, Pediatr", "Toshkent sh., Mirzo Ulug'bek tumani",
     "Mustaqillik shoh ko'chasi, 40 (demo manzil)", "Hamid Olimjon metrosi yaqinida", "+998 71 000 10 12 (demo)",
     41.3175, 69.3065),
    ("Yunusobod stomatologiya markazi (demo)", "stomatologiya", "Tish shifokori", "Toshkent sh., Yunusobod tumani",
     "Yunusobod 11-kvartal (demo manzil)", "Bodomzor metrosi yonida", "+998 71 000 10 21 (demo)", 41.3420, 69.2860),
    ("Sergeli tuman tibbiyot birlashmasi (demo)", "tuman shifoxonasi", "", "Toshkent sh., Sergeli tumani",
     "Sergeli 4-mavze (demo manzil)", "", "+998 71 000 10 33 (demo)", 41.2205, 69.2240),
]

# slug, nomi, hudud, manzil, mo'ljal, lat, lng, telefon, [(mutaxassislik, shifokor, daqiqa)]
CLINICS = [
    ("demo-yunusobod", "Yunusobod Shifo (demo)", "Toshkent sh., Yunusobod tumani",
     "Amir Temur ko'chasi, 107 (demo manzil)", "Yunusobod 4-kvartal, Minor metrosi yaqinida", 41.3445, 69.2840,
     "+998 71 000 00 01 (demo)",
     [("Terapevt", "Dr. Sobirova Gulnora (demo)", 30), ("Tish shifokori", "Dr. Nazarov Ulug'bek (demo)", 30)]),
    ("demo-mirzo-ulugbek", "Ulug'bek Med (demo)", "Toshkent sh., Mirzo Ulug'bek tumani",
     "Buyuk Ipak Yo'li ko'chasi, 25 (demo manzil)", "Buyuk Ipak Yo'li metrosi yonida", 41.3262, 69.3345,
     "+998 71 000 00 02 (demo)",
     [("Terapevt", "Dr. Islomov Javlon (demo)", 30), ("Kardiolog", "Dr. Yusupova Madina (demo)", 40)]),
    ("demo-sergeli", "Sergeli Oila klinikasi (demo)", "Toshkent sh., Sergeli tumani",
     "Sergeli 6-mavze, 12 (demo manzil)", "Sergeli dehqon bozori ro'parasida", 41.2270, 69.2190,
     "+998 71 000 00 03 (demo)",
     [("Terapevt", "Dr. Qodirov Anvar (demo)", 30), ("Pediatr", "Dr. Ergasheva Shahnoza (demo)", 30)]),
]
DEMO_CHILONZOR = ("Toshkent sh., Chilonzor tumani", "Chilonzor metrosi yaqinida", 41.2756, 69.2040)


class Command(BaseCommand):
    help = "Bir nechta demo klinika (turli tumanlarda, koordinatalari bilan)"

    @transaction.atomic
    def handle(self, *args, **opts):
        today = timezone.localdate()
        paid = today + dt.timedelta(days=60)
        for slug, name, district, address, landmark, lat, lng, phone, doctors in CLINICS:
            clinic, created = Clinic.objects.get_or_create(slug=slug, defaults={
                "name": name, "district": district, "address": address, "landmark": landmark,
                "latitude": lat, "longitude": lng, "phone": phone, "active": True, "paid_until": paid})
            for spec_name, doc_name, minutes in doctors:
                spec, _ = Specialty.objects.get_or_create(clinic=clinic, name=spec_name,
                                                          defaults={"required_docs": DOCS})
                doc, _ = Doctor.objects.get_or_create(full_name=doc_name, specialty=spec,
                                                      defaults={"slot_minutes": minutes})
                generate_slots(doc, today, 14)
            self.stdout.write(f"{'+ yaratildi' if created else '= bor edi  '}  {name}  (/k/{slug}/)")

        for name, kind, services, district, address, landmark, phone, lat, lng in OTHERS:
            _, created = OtherHospital.objects.get_or_create(name=name, defaults={
                "kind": kind, "services": services, "district": district, "address": address, "landmark": landmark,
                "phone": phone, "latitude": lat, "longitude": lng})
            self.stdout.write(f"{'+ yaratildi' if created else '= bor edi  '}  {name}  (hamkor emas, faqat ma'lumot)")

        demo = Clinic.objects.filter(slug="demo").first()
        if demo and demo.latitude is None:
            demo.district = demo.district or DEMO_CHILONZOR[0]
            demo.landmark = demo.landmark or DEMO_CHILONZOR[1]
            demo.latitude, demo.longitude = DEMO_CHILONZOR[2], DEMO_CHILONZOR[3]
            demo.save()
            self.stdout.write("Demo klinikaga Chilonzor koordinatasi berildi.")
        self.stdout.write(self.style.SUCCESS("Tayyor. Bosh sahifa (/) dagi AI endi eng yaqin klinikani tanlaydi."))
