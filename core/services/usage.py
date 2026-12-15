"""AI sarfini yozish va narxini hisoblash.

Narxlar .env da (AI_PRICE_*): Google AI Studio narxlar sahifasidagi qiymatlar, 1 mln token uchun AQSh dollarida.
Narx berilmagan bo'lsa xarajat hisoblanmaydi (taxmin qilinmaydi) — panel faqat token va daqiqalarni ko'rsatadi.
"""
import logging

from django.conf import settings

from core.models import AIUsage

log = logging.getLogger(__name__)
AUDIO_TOKENS_PER_SECOND = 32  # Gemini: 1 soniya audio = 32 token


def record(clinic, doctor, source, result):
    """scribe() natijasidagi "usage"ni olib tashlab bazaga yozadi. Xato — asosiy ishni to'xtatmaydi."""
    u = result.pop("usage", None) if isinstance(result, dict) else None
    if not u or clinic is None:
        return None
    try:
        return AIUsage.objects.create(
            clinic=clinic, doctor=doctor, source=source[:12], model=(u.get("model") or "")[:60],
            input_tokens=u.get("in") or 0, output_tokens=u.get("out") or 0,
            audio_seconds=round((u.get("audio_tokens") or 0) / AUDIO_TOKENS_PER_SECOND))
    except Exception:  # noqa: BLE001 — hisob yozilmasa ham yozuv bemorga kerak
        log.exception("AI sarfi yozilmadi")
        return None


def prices():
    """(kirish matn, kirish audio, chiqish) $/1M token va so'm kursi; narx berilmagan bo'lsa None."""
    def f(name):
        try:
            v = float(getattr(settings, name, "") or 0)
        except (TypeError, ValueError):
            v = 0
        return v
    p_in, p_audio, p_out, rate = f("AI_PRICE_IN"), f("AI_PRICE_AUDIO_IN"), f("AI_PRICE_OUT"), f("USD_UZS")
    if not (p_in and p_out):
        return None
    return {"in": p_in, "audio": p_audio or p_in, "out": p_out, "rate": rate}


def cost_usd(input_tokens, output_tokens, audio_seconds, p):
    """Bir guruh so'rovning dollardagi narxi (audio tokenlari kirishdan ajratib audio narxida)."""
    if p is None:
        return None
    audio_tok = audio_seconds * AUDIO_TOKENS_PER_SECOND
    text_tok = max(input_tokens - audio_tok, 0)
    return (text_tok * p["in"] + audio_tok * p["audio"] + output_tokens * p["out"]) / 1_000_000
