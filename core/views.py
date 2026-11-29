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
from core.services.chat import ChatService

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
    slug = str(body.get("clinic") or "")
    if not slug and channel == "web":
        return _router_chat(request, body, user_id)  # bosh sahifa: klinika hali tanlanmagan
    clinic = Clinic.objects.filter(slug=slug).first() if SLUG_RE.match(slug) else None
    if clinic is None:
        return _error("Klinika topilmadi", 404)

    if channel == "telegram":
        if not _bot_secret_ok(request):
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
    if _rate_limited(f"{clinic.id}:{channel}:{user_id}") or (channel == "web" and _rate_limited(f"ip:{ip}")):
        return _error("Juda ko'p so'rov. Bir daqiqadan keyin urinib ko'ring", 429)

    result = get_service().handle(clinic, channel, user_id, text)
    return JsonResponse(result)


@require_GET
def tls_check(request):
    """Caddy 'on_demand_tls' so'raydi: shu domenga HTTPS sertifikat olinsinmi? Faqat asosiy domen va mavjud
    klinika subdomenlari — begona domenlar uchun sertifikat olinmaydi."""
    from core.middleware import clinic_slug_from_host
    domain = (request.GET.get("domain") or "").lower().strip(".")
    base = settings.BASE_DOMAIN
    if base and domain in (base, f"www.{base}"):
        return JsonResponse({"ok": True})
    slug = clinic_slug_from_host(domain)
    if slug and Clinic.objects.filter(slug=slug).exists():
        return JsonResponse({"ok": True})
    return _error("Noma'lum domen", 404)


_router = None


def get_router():
    global _router
    if _router is None:
        from core.services.router import RouterService
        _router = RouterService(lambda: get_service().llm)
    return _router


def _router_chat(request, body, user_id):
    """Bosh sahifadagi AI: manzil so'rab eng yaqin klinikaga yo'naltiradi, so'ng suhbat klinikaga o'tadi."""
    if not WEB_USER_ID_RE.match(user_id):
        return _error("user_id noto'g'ri", 400)
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        return _error("Xabar bo'sh", 400)
    text = text.strip()
    if len(text) > settings.CHAT_MAX_TEXT:
        return _error(f"Xabar juda uzun ({settings.CHAT_MAX_TEXT} belgidan oshmasin)", 400)
    location = body.get("location")
    if not isinstance(location, dict):
        location = None
    ip = request.META.get("REMOTE_ADDR", "?")
    if _rate_limited(f"router:web:{user_id}") or _rate_limited(f"ip:{ip}"):
        return _error("Juda ko'p so'rov. Bir daqiqadan keyin urinib ko'ring", 429)
    return JsonResponse(get_router().handle(get_service(), "web", user_id, text, location=location))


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
