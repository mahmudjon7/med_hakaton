import hmac
import json
import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from core.models import Clinic
from core.services.chat import FALLBACK_TECH, ChatService
from core.services.llm import LLMError

log = logging.getLogger(__name__)

USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SLUG_RE = re.compile(r"^[-a-zA-Z0-9_]{1,50}$")
WEB_USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")  # veb: tasodifiy UUID, taxmin qilib bo'lmaydi

_service = None


def get_service():
    global _service
    if _service is None:
        _service = ChatService()
    return _service


def _error(message, status):
    return JsonResponse({"error": message}, status=status)


def _rate_limited(key):
    cache_key = f"rl:{key}"
    cache.add(cache_key, 0, timeout=60)
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=60)
        count = 1
    return count > settings.CHAT_RATE_LIMIT_PER_MIN


class _Reject(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.response = _error(message, status)


def _check_sender(request, data):
    """Klinika, kanal, user_id va so'rovlar chegarasi — /api/chat va /api/voice uchun umumiy."""
    channel = data.get("channel")
    user_id = str(data.get("user_id") or "")
    slug = str(data.get("clinic") or "")
    clinic = Clinic.objects.filter(slug=slug).first() if SLUG_RE.match(slug) else None
    if clinic is None:
        raise _Reject("Klinika topilmadi", 404)
    if channel == "telegram":
        if not _bot_secret_ok(request):
            raise _Reject("Ruxsat yo'q", 403)
        if not USER_ID_RE.match(user_id):
            raise _Reject("user_id noto'g'ri", 400)
    elif channel == "web":
        if not WEB_USER_ID_RE.match(user_id):
            raise _Reject("user_id noto'g'ri", 400)
    else:
        raise _Reject("channel 'telegram' yoki 'web' bo'lishi kerak", 400)
    ip = request.META.get("REMOTE_ADDR", "?")
    if _rate_limited(f"{clinic.id}:{channel}:{user_id}") or (channel == "web" and _rate_limited(f"ip:{ip}")):
        raise _Reject("Juda ko'p so'rov. Bir daqiqadan keyin urinib ko'ring", 429)
    return clinic, channel, user_id


@csrf_exempt  # bot va veb JSON orqali; telegram kanali umumiy maxfiy kalit bilan himoyalangan
@require_POST
def api_chat(request):
    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("JSON noto'g'ri", 400)
    if not isinstance(body, dict):
        return _error("JSON obyekt kerak", 400)

    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        return _error("Xabar bo'sh", 400)
    text = text.strip()
    if len(text) > settings.CHAT_MAX_TEXT:
        return _error(f"Xabar juda uzun ({settings.CHAT_MAX_TEXT} belgidan oshmasin)", 400)
    try:
        clinic, channel, user_id = _check_sender(request, body)
    except _Reject as r:
        return r.response

    result = get_service().handle(clinic, channel, user_id, text)
    return JsonResponse(result)


VOICE_MAX_BYTES = 4 * 1024 * 1024          # ~1–2 daqiqa nutq
VOICE_TYPES = {"audio/wav", "audio/x-wav", "audio/wave", "audio/ogg", "audio/mpeg", "audio/mp3",
               "audio/aac", "audio/mp4", "audio/x-m4a", "audio/flac"}
NO_SPEECH = "Ovozingizni tushuna olmadim. Iltimos, yana bir bor aniqroq gapiring yoki yozib yuboring."


@csrf_exempt  # /api/chat bilan bir xil himoya (telegram — maxfiy kalit, veb — tasodifiy user_id + chegara)
@require_POST
def api_voice(request):
    """Ovozli xabar: audio -> matn (Gemini) -> odatdagi AI suhbat. Javobda transcript ham qaytadi."""
    audio = request.FILES.get("audio")
    if audio is None:
        return _error("Audio fayl yo'q", 400)
    if audio.size > VOICE_MAX_BYTES:
        return _error("Ovozli xabar juda uzun. Qisqaroq gapiring (1 daqiqagacha).", 400)
    mime = (audio.content_type or "").split(";")[0].strip().lower()
    if mime not in VOICE_TYPES:
        return _error("Bu audio formati qo'llab-quvvatlanmaydi", 400)
    try:
        clinic, channel, user_id = _check_sender(request, request.POST)
    except _Reject as r:
        return r.response

    service = get_service()
    if not clinic.service_ok:  # AI ga pul sarflamasdan
        return JsonResponse({"transcript": "", **service.handle(clinic, channel, user_id, "ovozli xabar")})
    try:
        transcript = service.llm.transcribe(audio.read(), mime)
    except LLMError:
        log.exception("Transkripsiya xatosi")
        return JsonResponse({"transcript": "", "reply": FALLBACK_TECH, "booking": None})
    if not transcript:
        return JsonResponse({"transcript": "", "reply": NO_SPEECH, "booking": None})
    result = service.handle(clinic, channel, user_id, transcript)
    return JsonResponse({"transcript": transcript, **result})


def _bot_secret_ok(request):
    secret = settings.BOT_SHARED_SECRET
    given = request.headers.get("X-Bot-Secret", "")
    return bool(secret) and hmac.compare_digest(given.encode(), secret.encode())


@require_GET
def api_bots(request):
    """Bot jarayoni uchun: qaysi klinikalarning boti ishlashi kerak (token faqat maxfiy kalit bilan)."""
    if not _bot_secret_ok(request):
        return _error("Ruxsat yo'q", 403)
    bots = [{"clinic": c.slug, "name": c.name, "token": c.telegram_bot_token}
            for c in Clinic.objects.exclude(telegram_bot_token="").order_by("id")]
    return JsonResponse({"bots": bots})


@require_GET
@ensure_csrf_cookie
def clinic_chat_page(request, slug):
    clinic = get_object_or_404(Clinic, slug=slug)
    return render(request, "chat.html", {"clinic": clinic})


@require_GET
def chat_page(request):
    """Eski /chat/ havolasi: birinchi faol klinikaga yo'naltiradi."""
    clinic = Clinic.objects.filter(active=True).order_by("id").first()
    if clinic is None:
        raise Http404("Klinika yo'q")
    return redirect("clinic_chat_page", slug=clinic.slug)
