"""Qabul AI Telegram bot. O'zida mantiq yo'q: har xabarni backend /api/chat ga yuboradi.

Ishga tushirish: python -m bot.main
"""
import asyncio
import logging
import os
from pathlib import Path

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.filters import CommandStart
from aiogram.types import Message
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
SECRET = os.getenv("BOT_SHARED_SECRET", "")

ERROR_TEXT = "Kechirasiz, texnik nosozlik. Bir ozdan keyin urinib ko'ring yoki klinika registraturasiga qo'ng'iroq qiling."
VOICE_TEXT = "Hozircha ovozli xabarni tushuna olmayman, iltimos, yozib yuboring."

log = logging.getLogger("bot")
dp = Dispatcher()
http: httpx.AsyncClient | None = None


async def ask_backend(user_id: int, text: str) -> str:
    try:
        r = await http.post(
            f"{BACKEND_URL}/api/chat",
            json={"channel": "telegram", "user_id": str(user_id), "text": text},
            headers={"X-Bot-Secret": SECRET},
        )
    except httpx.HTTPError as e:
        log.warning("Backend bilan aloqa yo'q: %s", type(e).__name__)
        return ERROR_TEXT
    if r.status_code == 200:
        return r.json().get("reply") or ERROR_TEXT
    if r.status_code in (400, 429):
        return r.json().get("error") or ERROR_TEXT
    log.warning("Backend %s qaytardi", r.status_code)
    return ERROR_TEXT


@dp.message(CommandStart())
async def on_start(message: Message):
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await message.answer(await ask_backend(message.from_user.id, "Assalomu alaykum"))


@dp.message(F.text)
async def on_text(message: Message):
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await message.answer(await ask_backend(message.from_user.id, message.text))


@dp.message(F.voice)
async def on_voice(message: Message):
    await message.answer(VOICE_TEXT)


@dp.message()
async def on_other(message: Message):
    await message.answer("Iltimos, savolingizni matn ko'rinishida yozing.")


async def main():
    global http
    logging.basicConfig(level=logging.INFO)
    if not TOKEN or not SECRET:
        raise SystemExit("TELEGRAM_BOT_TOKEN va BOT_SHARED_SECRET .env da bo'lishi kerak")
    http = httpx.AsyncClient(timeout=60)
    try:
        await dp.start_polling(Bot(TOKEN))
    finally:
        await http.aclose()


if __name__ == "__main__":
    asyncio.run(main())
