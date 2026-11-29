"""Hakamlar demosi uchun: bazaning "toza" nusxasi va har kecha shu holatga qaytarish.

  python manage.py demo_snapshot --save      # hozirgi (toza) holatni saqlash: <baza papkasi>/demo_golden.sqlite3
  python manage.py demo_snapshot --restore   # bazani shu nusxaga qaytarish (avval backup_db zaxira oladi)

Xavfsizlik: --restore faqat DEMO_OPEN=1 bo'lganda ishlaydi (haqiqiy ishda bazani hech qachon almashtirmaydi).
"""
import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection


def _copy(src, dst):
    s, d = sqlite3.connect(src), sqlite3.connect(dst, timeout=30)
    try:
        s.backup(d)
    finally:
        d.close()
        s.close()


class Command(BaseCommand):
    help = "Demo bazaning toza nusxasini saqlash yoki unga qaytarish"

    def add_arguments(self, parser):
        g = parser.add_mutually_exclusive_group(required=True)
        g.add_argument("--save", action="store_true")
        g.add_argument("--restore", action="store_true")

    def handle(self, *args, save, restore, **opts):
        db = Path(settings.DATABASES["default"]["NAME"])
        golden = db.parent / "demo_golden.sqlite3"
        connection.close()
        if save:
            _copy(db, golden)
            self.stdout.write(self.style.SUCCESS(f"Toza nusxa saqlandi: {golden}"))
            return
        if not settings.DEMO_OPEN:
            raise CommandError("DEMO_OPEN=1 emas — haqiqiy rejimda baza almashtirilmaydi.")
        if not golden.exists():
            raise CommandError(f"Toza nusxa yo'q: {golden} (avval --save)")
        call_command("backup_db", "--keep", "14", stdout=self.stdout)
        _copy(golden, db)
        self.stdout.write(self.style.SUCCESS("Demo ma'lumotlar toza holatga qaytarildi."))
