"""Shaxsiy ma'lumotlarni himoyalash: shifrlash (pasport, JSHSHIR, audio, o'quv matnlari) va niqoblash.

Kalit: .env dagi DATA_ENCRYPTION_KEY (Fernet kaliti). Berilmagan bo'lsa DJANGO_SECRET_KEY dan hosil qilinadi —
u holda SECRET_KEY o'zgarsa, eski shifrlangan ma'lumotni ochib bo'lmaydi (DEPLOY.md da yozilgan).
"""
import base64
import hashlib
import os
import re
from datetime import date

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models

_PREFIX = "enc1:"


def _fernet():
    key = os.getenv("DATA_ENCRYPTION_KEY", "").strip()
    if not key:
        key = base64.urlsafe_b64encode(hashlib.sha256(("qabul-data:" + settings.SECRET_KEY).encode()).digest())
    return Fernet(key)


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    return _fernet().decrypt(token)


def encrypt_text(value: str) -> str:
    if not value:
        return ""
    return _PREFIX + _fernet().encrypt(value.encode()).decode()


def decrypt_text(value: str) -> str:
    if not value or not value.startswith(_PREFIX):
        return value or ""  # eski (shifrlanmagan) qiymat
    try:
        return _fernet().decrypt(value[len(_PREFIX):].encode()).decode()
    except InvalidToken:
        return ""  # kalit almashgan — ochib bo'lmaydi; xato bilan sahifani yiqitmaymiz


class EncryptedTextField(models.TextField):
    """Bazada shifrlangan, kodda oddiy matn. Qidiruv (filter) bu maydon bo'yicha ishlamaydi."""

    def from_db_value(self, value, expression, connection):
        return decrypt_text(value)

    def to_python(self, value):
        return decrypt_text(value) if isinstance(value, str) else value

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return encrypt_text(value) if value else ""


# --- Pasport va JSHSHIR (PINFL) ---
_CYR = str.maketrans("АВСЕНКМОРТХУ", "ABCEHKMOPTXY")
PASSPORT_RE = re.compile(r"^[A-Z]{2}\d{7}$")
PINFL_RE = re.compile(r"^[1-6]\d{13}$")


def normalize_passport(value: str) -> str:
    """'ab 123-45-67', 'АВ 1234567' -> 'AB1234567'. Noto'g'ri bo'lsa ham qaytaradi (shifokor tekshiradi)."""
    s = (value or "").upper().translate(_CYR)
    return re.sub(r"[^A-Z0-9?\[\]]", "", s)[:20]


def normalize_pinfl(value: str) -> str:
    return re.sub(r"[^0-9?\[\]]", "", value or "")[:20]


def pinfl_info(pinfl: str):
    """JSHSHIR tuzilishi: 1-raqam — asr va jins, 2–7 — tug'ilgan sana KKOOYY. To'g'ri bo'lsa (sana, jins)."""
    if not PINFL_RE.match(pinfl or ""):
        return None
    first = int(pinfl[0])
    century = {1: 1800, 2: 1800, 3: 1900, 4: 1900, 5: 2000, 6: 2000}[first]
    try:
        born = date(century + int(pinfl[5:7]), int(pinfl[3:5]), int(pinfl[1:3]))
    except ValueError:
        return None
    return born, ("erkak" if first % 2 else "ayol")


def mask(value: str, keep_start=2, keep_end=2) -> str:
    """Telegram xabari va ro'yxatlar uchun: AB*****67."""
    v = value or ""
    if len(v) <= keep_start + keep_end:
        return "*" * len(v)
    return v[:keep_start] + "*" * (len(v) - keep_start - keep_end) + v[-keep_end:]


# Transkriptdagi pasport/JSHSHIR raqamlari (ko'rinadigan matnda yashiriladi; to'liq matn — faqat shifrlangan
# o'quv yozuvida). 7+ raqamli ketma-ketlik (bo'shliq/chiziqcha bilan bo'lingan bo'lsa ham) va "AB 1234567".
_ID_IN_TEXT = re.compile(r"(?:\b[A-ZА-Я]{2}\s?)?(?:\d[\s\-]?){6,}\d")


def mask_ids_in_text(text: str) -> str:
    """Raqam bilan («AB 1234567») va so'z bilan («bir ikki uch...») aytilgan pasport, JSHSHIR, telefonni yashiradi."""
    from core.services.spoken_ids import mask_spoken
    return mask_spoken(_ID_IN_TEXT.sub("[raqam yashirildi]", text or ""))
