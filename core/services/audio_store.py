"""AI-kotib audiolarini o'qitish uchun shifrlab saqlash (faqat Clinic.store_audio yoqilgan klinikalarda)."""
import hashlib
import logging
import os
import uuid
from pathlib import Path

from django.conf import settings
from django.db.models.signals import post_delete
from django.dispatch import receiver

from core.models import ScribeAudio
from core.services.secure import decrypt_bytes, encrypt_bytes

log = logging.getLogger(__name__)


def store_dir() -> Path:
    """AUDIO_STORE_DIR yoki baza yonidagi "audio" papka (Docker'da /data/audio — o'sha volume)."""
    env = os.getenv("AUDIO_STORE_DIR", "").strip()
    if env:
        return Path(env)
    return Path(settings.DATABASES["default"]["NAME"]).resolve().parent / "audio"


def save_audio(clinic, doctor, data: bytes, mime: str, transcript: str, note=None):
    """Klinika rozi bo'lsa audio va AI transkripsiyasini saqlaydi; aks holda None. Xato — yozuvni to'xtatmaydi."""
    if not clinic.store_audio or not data:
        return None
    try:
        folder = store_dir()
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}.bin"
        (folder / name).write_bytes(encrypt_bytes(data))
        return ScribeAudio.objects.create(
            clinic=clinic, doctor=doctor, note=note, file_name=name, mime=mime[:30], size=len(data),
            sha256=hashlib.sha256(data).hexdigest(), transcript_ai=transcript or "", consent=True)
    except OSError:
        log.exception("Audio saqlanmadi (disk)")  # bemor ma'lumoti logga yozilmaydi — faqat xato turi
        return None


def read_audio(rec: ScribeAudio) -> bytes:
    return decrypt_bytes((store_dir() / rec.file_name).read_bytes())


@receiver(post_delete, sender=ScribeAudio)
def _delete_file(sender, instance, **kwargs):
    try:
        (store_dir() / instance.file_name).unlink(missing_ok=True)
    except OSError:
        log.warning("Audio fayl o'chirilmadi: %s", instance.file_name)
