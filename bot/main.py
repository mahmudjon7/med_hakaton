"""Qabul AI Telegram botlari: bitta jarayon barcha klinikalarning botlarini yuritadi.

Botlar ro'yxati backenddan (/api/bots) olinadi va har daqiqada yangilanadi: super panelda yangi
klinika tokeni qo'shilsa yoki o'zgarsa, jarayonni qayta ishga tushirish shart emas.
Botda mantiq yo'q: har xabar klinika belgisi bilan /api/chat ga yuboriladi.

Ishga tushirish: python -m bot.main
"""
import asyncio
import logging
import os
from pathlib import Path

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandStart
from aiogram.types import Message
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
SECRET = os.getenv("BOT_SHARED_SECRET", "")
REFRESH_SECONDS = 60

ERROR_TEXT = "Kechirasiz, texnik nosozlik. Bir ozdan keyin urinib ko'ring yoki klinika registraturasiga qo'ng'iroq qiling."
VOICE_TEXT = "Ovozli xabarni yuklab bo'lmadi, iltimos, qayta yuboring yoki yozib yuboring."
MAX_VOICE_SEC = 90

log = logging.getLogger("bot")
dp = Dispatcher()
http: httpx.AsyncClient | None = None
BOT_CLINIC: dict[int, str] = {}  # bot id -> klinika slug


async def ask_backend(bot_id: int, user_id: int, text: str) -> str:
    clinic = BOT_CLINIC.get(bot_id)
    if clinic is None:
        return ERROR_TEXT
    try:
        r = await http.post(
            f"{BACKEND_URL}/api/chat",
            json={"clinic": clinic, "channel": "telegram", "user_id": str(user_id), "text": text},
            headers={"X-Bot-Secret": SECRET},
        )
    except httpx.HTTPError as e:
        log.warning("Backend bilan aloqa yo'q: %s", type(e).__name__)
        return ERROR_TEXT
    if r.status_code == 200:
        return r.json().get("reply") or ERROR_TEXT
    if r.status_code in (400, 429):
        return r.json().get("error") or ERROR_TEXT
    log.warning("Backend %s qaytardi (klinika %s)", r.status_code, clinic)
    return ERROR_TEXT


@dp.message(CommandStart())
async def on_start(message: Message):
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await message.answer(await ask_backend(message.bot.id, message.from_user.id, "Assalomu alaykum"))


@dp.message(F.text)
async def on_text(message: Message):
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await message.answer(await ask_backend(message.bot.id, message.from_user.id, message.text))


async def ask_backend_voice(bot_id: int, user_id: int, audio: bytes, mime: str) -> str:
    clinic = BOT_CLINIC.get(bot_id)
    if clinic is None:
        return ERROR_TEXT
    try:
        r = await http.post(
            f"{BACKEND_URL}/api/voice",
            data={"clinic": clinic, "channel": "telegram", "user_id": str(user_id)},
            files={"audio": ("voice.ogg", audio, mime)},
            headers={"X-Bot-Secret": SECRET},
        )
    except httpx.HTTPError as e:
        log.warning("Backend bilan aloqa yo'q: %s", type(e).__name__)
        return ERROR_TEXT
    if r.status_code != 200:
        try:
            return r.json().get("error") or ERROR_TEXT
        except ValueError:
            return ERROR_TEXT
    data = r.json()
    reply = data.get("reply") or ERROR_TEXT
    transcript = data.get("transcript")
    # Bemor nimani eshitganimizni ko'rsin (xato eshitilgan bo'lsa, tuzatib yozadi)
    return f"🎤 «{transcript}»\n\n{reply}" if transcript else reply


@dp.message(F.voice | F.audio)
async def on_voice(message: Message):
    media = message.voice or message.audio
    if media.duration and media.duration > MAX_VOICE_SEC:
        await message.answer(f"Ovozli xabar juda uzun. Iltimos, {MAX_VOICE_SEC} soniyadan qisqaroq gapiring.")
        return
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    try:
        buf = await message.bot.download(media)
    except TelegramAPIError:
        await message.answer(VOICE_TEXT)
        return
    mime = getattr(media, "mime_type", None) or "audio/ogg"
    await message.answer(await ask_backend_voice(message.bot.id, message.from_user.id, buf.getvalue(), mime))


@dp.message()
async def on_other(message: Message):
    await message.answer("Iltimos, savolingizni matn ko'rinishida yozing.")


async def fetch_bot_list():
    """{token: clinic_slug} yoki None (backend javob bermasa)."""
    try:
        r = await http.get(f"{BACKEND_URL}/api/bots", headers={"X-Bot-Secret": SECRET})
        r.raise_for_status()
        return {b["token"]: b["clinic"] for b in r.json()["bots"]}
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log.warning("Botlar ro'yxatini olib bo'lmadi: %s", type(e).__name__)
        return None


async def make_bots(tokens: dict):
    """Faqat Telegram qabul qilgan tokenlardan Bot yaratadi (yaroqsiz token boshqalarni to'xtatmasin)."""
    bots = []
    BOT_CLINIC.clear()
    for token, clinic in tokens.items():
        bot = Bot(token)
        try:
            me = await bot.get_me()
        except (TelegramAPIError, ValueError) as e:
            log.error("Klinika %s boti tokeni ishlamadi: %s", clinic, type(e).__name__)
            await bot.session.close()
            continue
        BOT_CLINIC[bot.id] = clinic
        bots.append(bot)
        log.info("Bot @%s -> klinika %s", me.username, clinic)
    return bots


async def main():
    global http
    logging.basicConfig(level=logging.INFO)
    if not SECRET:
        raise SystemExit("BOT_SHARED_SECRET .env da bo'lishi kerak")
    http = httpx.AsyncClient(timeout=60)
    current: dict | None = None
    polling: asyncio.Task | None = None
    try:
        while True:
            tokens = await fetch_bot_list()
            crashed = polling is not None and polling.done()
            if crashed:
                log.warning("Polling to'xtab qoldi, qayta ishga tushirilmoqda")
                polling, current = None, None
            if tokens is not None and tokens != current:
                if polling is not None:
                    log.info("Botlar ro'yxati o'zgardi, qayta ulanmoqda")
                    await _stop(polling)
                    polling = None
                current = tokens
                bots = await make_bots(tokens)
                if bots:
                    polling = asyncio.create_task(dp.start_polling(*bots, handle_signals=False))
                else:
                    log.info("Ishlaydigan bot yo'q — super panelda klinikaga token kiriting")
            await asyncio.sleep(REFRESH_SECONDS)
    finally:
        if polling is not None:
            await _stop(polling)
        await http.aclose()


async def _stop(polling):
    try:
        await dp.stop_polling()
    except RuntimeError:  # polling allaqachon to'xtagan
        pass
    await asyncio.gather(polling, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
