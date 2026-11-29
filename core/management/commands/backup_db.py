"""Bazaning zaxira nusxasi (ishlab turgan saytni to'xtatmasdan, SQLite backup API bilan).

  python manage.py backup_db                 # <baza papkasi>/backups/db_YYYYMMDD_HHMMSS.sqlite3
  python manage.py backup_db --keep 14       # eng yangi 14 tasi qoladi, eskilari o'chiriladi

Docker: docker compose exec web python manage.py backup_db
"""
import re
import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "SQLite bazaning zaxira nusxasini oladi"

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=30, help="nechta eng yangi nusxa qolsin (standart 30)")
        parser.add_argument("--source", help="qaysi baza (standart: sozlamadagi asosiy baza)")

    def handle(self, *args, keep, source=None, **opts):
        src = Path(source or settings.DATABASES["default"]["NAME"])
        folder = src.parent / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / f"db_{timezone.localtime():%Y%m%d_%H%M%S}.sqlite3"
        with sqlite3.connect(src) as a, sqlite3.connect(dst) as b:
            a.backup(b)  # yozilayotgan paytda ham izchil nusxa
        # Faqat shu buyruq yaratgan nusxalar aylanadi; qo'lda olingan (db_before_... va h.k.) nusxalarga tegilmaydi
        own = sorted(f for f in folder.glob("db_*.sqlite3") if re.fullmatch(r"db_\d{8}_\d{6}\.sqlite3", f.name))
        old = own[:-keep] if keep > 0 else []
        for f in old:
            f.unlink()
        self.stdout.write(self.style.SUCCESS(f"Zaxira: {dst} ({dst.stat().st_size // 1024} KB)"
                                             + (f"; {len(old)} ta eski nusxa o'chirildi" if old else "")))
