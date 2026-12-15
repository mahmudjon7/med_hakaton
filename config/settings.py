"""Qabul AI — Django sozlamalari. Barcha maxfiy qiymatlar .env dan olinadi."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or ("dev-insecure-key" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY .env da berilmagan")

ALLOWED_HOSTS = [h for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "core",
    "panel",
    "ambulance",
    "superpanel",
    "public",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.ClinicSubdomainMiddleware",
    "core.demo.DemoReadOnlyMiddleware",
]

# Klinika subdomenlari: <slug>.BASE_DOMAIN (masalan klinika-1.byteforce-team.uz). Bo'sh — o'chiq (lokal).
BASE_DOMAIN = os.getenv("BASE_DOMAIN", "").strip().lower().strip(".")
# Markaziy backend: barcha shifoxonalarning kengaytmasi, desktop dasturi va telefon ilovasi FAQAT shu manzilga ulanadi
# (masalan https://qabul.byteforce-team.uz). Bo'sh bo'lsa — panel ochilgan manzil (lokal ishlash uchun).
BACKEND_URL = os.getenv("BACKEND_URL", "").strip().rstrip("/")
# AI narxi (biznes panel uchun): $ / 1 mln token. Google AI Studio narxlar sahifasidan; bo'sh — xarajat hisoblanmaydi
# Sukut: gemini-3.5-flash-lite pullik tarif (ai.google.dev/gemini-api/docs/pricing, 2026-12): kirish 0.30, chiqish 2.50
AI_PRICE_IN = os.getenv("AI_PRICE_IN", "0.30")
AI_PRICE_AUDIO_IN = os.getenv("AI_PRICE_AUDIO_IN", "0.30")
AI_PRICE_OUT = os.getenv("AI_PRICE_OUT", "2.50")
USD_UZS = os.getenv("USD_UZS", "")
# Hakamlar uchun: landingda parolsiz demo kirish tugmalari (core/demo.py). Haqiqiy ishda 0.
DEMO_OPEN = os.getenv("DEMO_OPEN", "0") == "1"
# Django texnik admini (/django-admin/): standart o'chiq — internetga ochilmaydi
DJANGO_ADMIN = os.getenv("DJANGO_ADMIN", "0") == "1"

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "web" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.demo.context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("DJANGO_DB_PATH") or BASE_DIR / "db.sqlite3",
        # Parallel yozuvlar navbat kutadi (bot + veb bir vaqtda band qilganda "database is locked" bo'lmasin)
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
        # Test bazasi faylda: haqiqiy parallel band qilish testi uchun (xotiradagi shared-cache lock beradi)
        "TEST": {"NAME": BASE_DIR / "test_db.sqlite3"},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
LOGIN_URL = "panel:login"
LOGIN_REDIRECT_URL = "panel:dashboard"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Qabul AI ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# Ixtiyoriy: bir nechta kalit vergul bilan (birinchisi asosiy). Bo'sh bo'lsa GEMINI_API_KEY ishlatiladi.
GEMINI_API_KEYS = os.getenv("GEMINI_API_KEYS", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "")
GEMINI_FALLBACK_MODELS = os.getenv("GEMINI_FALLBACK_MODELS", "")  # vergul bilan, 429 da navbat bilan
BOT_SHARED_SECRET = os.getenv("BOT_SHARED_SECRET", "")
CLINIC_ADDRESS = os.getenv("CLINIC_ADDRESS", "Toshkent sh., Namuna ko'chasi 1-uy (demo manzil)")
CHAT_HISTORY_LIMIT = 20
CHAT_MAX_TEXT = 1000
CHAT_RATE_LIMIT_PER_MIN = 20

# --- Server (DJANGO_DEBUG=0) uchun xavfsizlik ---
# CSRF_TRUSTED_ORIGINS: masalan https://qabul.example.uz (vergul bilan)
CSRF_TRUSTED_ORIGINS = [o for o in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]
if not DEBUG:
    # Statik fayllar (Django admin CSS) gunicorn orqasida — nginx bo'lmasa ham ishlaydi
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # nginx HTTPS ni proxy qiladi
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = os.getenv("DJANGO_SECURE_COOKIES", "1") == "1"
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"core": {"handlers": ["console"], "level": "INFO"},
                # serverda 500 xatolar logda ko'rinsin (docker compose logs web)
                "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False}},
}
