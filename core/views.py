import hmac
import json
import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from core.services.chat import ChatService

log = logging.getLogger(__name__)

USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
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


@csrf_exempt  # bot va veb JSON orqali; telegram kanali umumiy maxfiy kalit bilan himoyalangan
@require_POST
def api_chat(request):
    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("JSON noto'g'ri", 400)
    if not isinstance(body, dict):
        return _error("JSON obyekt kerak", 400)

    channel = body.get("channel")
    user_id = str(body.get("user_id") or "")
    text = body.get("text")

    if channel == "telegram":
        secret = settings.BOT_SHARED_SECRET
        given = request.headers.get("X-Bot-Secret", "")
        if not secret or not hmac.compare_digest(given.encode(), secret.encode()):
            return _error("Ruxsat yo'q", 403)
        if not USER_ID_RE.match(user_id):
            return _error("user_id noto'g'ri", 400)
    elif channel == "web":
        if not WEB_USER_ID_RE.match(user_id):
            return _error("user_id noto'g'ri", 400)
    else:
        return _error("channel 'telegram' yoki 'web' bo'lishi kerak", 400)

    if not isinstance(text, str) or not text.strip():
        return _error("Xabar bo'sh", 400)
    text = text.strip()
    if len(text) > settings.CHAT_MAX_TEXT:
        return _error(f"Xabar juda uzun ({settings.CHAT_MAX_TEXT} belgidan oshmasin)", 400)

    ip = request.META.get("REMOTE_ADDR", "?")
    if _rate_limited(f"{channel}:{user_id}") or (channel == "web" and _rate_limited(f"ip:{ip}")):
        return _error("Juda ko'p so'rov. Bir daqiqadan keyin urinib ko'ring", 429)

    result = get_service().handle(channel, user_id, text)
    return JsonResponse(result)


@require_GET
@ensure_csrf_cookie
def chat_page(request):
    return render(request, "chat.html")
