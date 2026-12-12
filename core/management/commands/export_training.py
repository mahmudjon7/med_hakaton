"""O'z nutq modelimizni o'qitish uchun: saqlangan audiolar (ochilgan) + transkripsiyalar -> papka + manifest.jsonl.

    python manage.py export_training --out D:/train/qabul_2026_12 [--clinic klinika-1] [--only-fixed]

Faqat rozilik bilan saqlangan audiolar (consent=True). Natija papkasida bemor ovozi va pasport raqamlari bor —
uni faqat o'qitish serverida saqlang va ishdan keyin o'chiring.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.models import ScribeAudio
from core.services.audio_store import read_audio

EXT = {"audio/ogg": "ogg", "audio/mp3": "mp3", "audio/mp4": "m4a", "audio/wav": "wav", "audio/aac": "aac",
       "audio/flac": "flac", "audio/webm": "webm"}
MASK = "[raqam yashirildi]"


class Command(BaseCommand):
    help = "AI-kotib audiolari va transkripsiyalarini o'qitish uchun eksport qiladi (manifest.jsonl)"

    def add_arguments(self, parser):
        parser.add_argument("--out", required=True)
        parser.add_argument("--clinic", default="")
        parser.add_argument("--only-fixed", action="store_true", help="faqat shifokor tuzatgan transkriptlar")

    def handle(self, out, clinic, only_fixed, **_):
        folder = Path(out)
        if folder.exists() and any(folder.iterdir()):
            raise CommandError(f"{folder} bo'sh emas — yangi papka bering")
        (folder / "audio").mkdir(parents=True, exist_ok=True)
        qs = ScribeAudio.objects.filter(consent=True).select_related("clinic", "doctor__specialty").order_by("pk")
        if clinic:
            qs = qs.filter(clinic__slug=clinic)
        n = skipped = 0
        with open(folder / "manifest.jsonl", "w", encoding="utf-8") as mf:
            for rec in qs:
                # Shifokor tuzatgan matn — eng to'g'ri; unda yashirilgan raqam bo'lsa AI matni olinadi
                fixed = rec.transcript_fixed if rec.transcript_fixed and MASK not in rec.transcript_fixed else ""
                text = fixed or ("" if only_fixed else rec.transcript_ai)
                if not text.strip():
                    skipped += 1
                    continue
                try:
                    data = read_audio(rec)
                except Exception:  # fayl yo'q yoki kalit almashgan
                    skipped += 1
                    continue
                name = f"audio/{rec.pk}.{EXT.get(rec.mime, 'bin')}"
                (folder / name).write_bytes(data)
                mf.write(json.dumps({
                    "audio": name, "text": text, "text_source": "doctor" if fixed else "ai",
                    "mime": rec.mime, "clinic": rec.clinic.slug,
                    "specialty": rec.doctor.specialty.name if rec.doctor else "",
                    "created": rec.created_at.date().isoformat(),
                }, ensure_ascii=False) + "\n")
                n += 1
        self.stdout.write(self.style.SUCCESS(f"{n} ta yozuv eksport qilindi ({skipped} tasi o'tkazib yuborildi) -> {folder}"))
