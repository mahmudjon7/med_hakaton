"""OpenStreetMap'dan olingan HAQIQIY shifoxonalarni "Boshqa shifoxonalar" ga qo'shadi (har hududdan N tadan).

Ular hamkor EMAS: AI ularni faqat ma'lumot sifatida ("yaqin atrofda bunday shifoxonalar ham bor") ko'rsatadi,
ularga qabulga yozmaydi. Ma'lumot: © OpenStreetMap hissadorlari, ODbL litsenziyasi.

  python manage.py import_osm_hospitals osm_hospitals.json            # har hududdan 10 tadan
  python manage.py import_osm_hospitals osm_hospitals.json --per-region 5 --dry-run

JSON tuzilishi (yig'uvchi skript chiqaradi): {"UZ-SA": {"region": "Samarqand viloyati", "items": [Overpass elementlari]}}
Qayta ishga tushirish xavfsiz: shu nomdagi va 300 m ichidagi shifoxona bo'lsa — qo'shilmaydi.
"""
import json
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import OtherHospital
from core.services.router import haversine_km

SOURCE_KIND = "shifoxona · OpenStreetMap"
GENERIC = re.compile(r"^(больница|госпиталь|hospital|shifoxona|kasalxona|поликлиника)$", re.IGNORECASE)
# Bemor odatda murojaat qilmaydigan muassasalar (OSM ularni ham "hospital" deb belgilaydi) — tashlanadi
EXCLUDE = re.compile(r"санитар|sanitar|эпидем|epidem|санатор|sanator|туберкул|tuberkul|ветерин|veterinar|морг|"
                     r"судебн|sud-tibbiy|наркол|narkolog|лепро|lepro", re.IGNORECASE)


def _name(t):
    return (t.get("name:uz") or t.get("name") or t.get("name:ru") or "").strip()


def _address(t):
    parts = [t.get("addr:street", ""), t.get("addr:housenumber", "")]
    street = " ".join(p for p in parts if p).strip()
    return ", ".join(p for p in [t.get("addr:city") or t.get("addr:district", ""), street] if p)[:250]


def _phone(t):
    raw = (t.get("phone") or t.get("contact:phone") or "").split(";")[0].strip()
    return raw[:60]


def _coords(e):
    if "center" in e:
        return e["center"]["lat"], e["center"]["lon"]
    if "lat" in e:
        return e["lat"], e["lon"]
    return None


def pick(items, n):
    """Eng ma'lumotli N ta: telefon va manzili borlari birinchi, umumiy nomlar va takrorlar tashlanadi."""
    seen, out = set(), []
    scored = []
    for e in items:
        t = e.get("tags") or {}
        name, pos = _name(t), _coords(e)
        if not name or not pos or GENERIC.match(name) or EXCLUDE.search(name) or len(name) < 4:
            continue
        score = (2 if _phone(t) else 0) + (1 if _address(t) else 0) + (1 if t.get("name:uz") else 0)
        scored.append((-score, name.lower(), e))
    for _, key, e in sorted(scored, key=lambda x: (x[0], x[1])):
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
        if len(out) >= n:
            break
    return out


class Command(BaseCommand):
    help = "OpenStreetMap shifoxonalarini 'Boshqa shifoxonalar' ga import qiladi (hamkor emas, faqat ma'lumot)"

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--per-region", type=int, default=10)
        parser.add_argument("--dry-run", action="store_true")

    @transaction.atomic
    def handle(self, *args, path, per_region, dry_run, **opts):
        try:
            data = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise CommandError(f"Faylni o'qib bo'lmadi: {e}") from e
        existing = list(OtherHospital.objects.values_list("name", "latitude", "longitude"))
        total = 0
        for code, block in sorted(data.items()):
            region, added = block.get("region", code), 0
            for e in pick(block.get("items", []), per_region):
                t = e.get("tags") or {}
                name, (lat, lng) = _name(t), _coords(e)
                dup = any(n.lower() == name.lower() and la is not None and haversine_km(la, lo, lat, lng) < 0.3
                          for n, la, lo in existing)
                if dup:
                    continue
                if not dry_run:
                    OtherHospital.objects.create(
                        name=name[:200], kind=SOURCE_KIND, services="", district=region, address=_address(t),
                        phone=_phone(t), latitude=lat, longitude=lng, active=True)
                existing.append((name, lat, lng))
                added += 1
            total += added
            self.stdout.write(f"{region}: +{added}")
        if dry_run:
            transaction.set_rollback(True)
        self.stdout.write(self.style.SUCCESS(
            f"{'(sinov) ' if dry_run else ''}Jami qo'shildi: {total}. Manba: © OpenStreetMap hissadorlari (ODbL)."))
