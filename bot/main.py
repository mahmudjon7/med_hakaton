"""Qabul AI Telegram botlari: bitta jarayon barcha klinikalarning botlarini yuritadi.

Botlar ro'yxati backenddan (/api/bots) olinadi va har daqiqada yangilanadi: super panelda yangi
klinika tokeni qo'shilsa yoki o'zgarsa, jarayonni qayta ishga tushirish shart emas.
Botda mantiq yo'q: har xabar klinika belgisi bilan /api/chat ga yuboriladi.

Ishga tushirish: python -m bot.main
"""
import asyncio
import io
import logging
import os
import re
from pathlib import Path

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           Message, ReplyKeyboardMarkup)
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
SECRET = os.getenv("BOT_SHARED_SECRET", "")
REFRESH_SECONDS = 60

ERROR_TEXT = "Kechirasiz, texnik nosozlik. Bir ozdan keyin urinib ko'ring yoki klinika registraturasiga qo'ng'iroq qiling."
VOICE_TEXT = "Hozircha ovozli xabarni tushuna olmayman, iltimos, yozib yuboring."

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
async def on_start(message: Message, command: CommandObject):
    # Paneldagi «Botni ochish va ulash» tugmasi: t.me/<bot>?start=QA-XXXXXX -> shu zahoti shifokor sifatida ulanadi
    if command.args and KEY_RE.match(command.args):
        await _link(message, command.args)
        return
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await message.answer(await ask_backend(message.bot.id, message.from_user.id, "Assalomu alaykum"))


# --- Shifokor rejimi: paneldan olingan kalit -> ulanish; audio -> AI-kotib yozuvi + bazaga saqlash, Excel/JSON ---

KEY_RE = re.compile(r"^\s*(QA-[A-Z0-9]{6})\s*$", re.IGNORECASE)
SCRIBE_TIMEOUT = 180  # backend AI-kotib uchun 120 s gacha kutadi
AUDIO_BTN = "🎙 Audio yuborish"
HELP_BTN = "❓ Qanday ishlaydi"
DOCTOR_KB = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=AUDIO_BTN)], [KeyboardButton(text=HELP_BTN)]],
                                resize_keyboard=True, is_persistent=True,
                                input_field_placeholder="Ovozli xabar yoki audio fayl yuboring")
AUDIO_HELP = ("🎙 Qabul suhbatini yuboring:\n"
              "• Ovozli xabar — pastdagi mikrofon tugmasini bosib turing va gapiring;\n"
              "• yoki telefoningizdagi audio faylni (mp3, m4a, ogg, wav) 📎 orqali yuboring.\n\n"
              "AI-kotib shifokor gaplarini tahlil qilib tibbiy yozuv tuzadi. Keyin «✅ Bazaga saqlash», "
              "«📊 Excel» yoki «📄 JSON» ni tanlaysiz.")


def _ids(event):
    return BOT_CLINIC.get(event.bot.id), str(event.from_user.id)


async def _post_json(path, payload):
    try:
        r = await http.post(f"{BACKEND_URL}{path}", json=payload, headers={"X-Bot-Secret": SECRET})
    except httpx.HTTPError as e:
        log.warning("Backend bilan aloqa yo'q: %s", type(e).__name__)
        return 0, {}
    is_json = r.headers.get("content-type", "").startswith("application/json")
    return r.status_code, (r.json() if is_json else {})


@dp.message(Command("chiqish"))
async def on_unlink(message: Message):
    clinic, uid = _ids(message)
    _, data = await _post_json("/api/bot/unlink", {"clinic": clinic, "user_id": uid})
    await message.answer("Shifokor rejimi o'chirildi." if data.get("ok") else "Siz shifokor sifatida ulanmagansiz.")


async def _link(message: Message, raw_code: str):
    clinic, uid = _ids(message)
    code = KEY_RE.match(raw_code).group(1).upper()
    _, data = await _post_json("/api/bot/link", {"clinic": clinic, "user_id": uid, "code": code})
    if data.get("ok"):
        await message.answer(
            f"✅ Siz {data['doctor']} ({data['specialty']}) sifatida ulandingiz.\n\n" + AUDIO_HELP +
            "\n\nShifokor rejimidan chiqish: /chiqish", reply_markup=DOCTOR_KB)
    else:
        await message.answer(data.get("error") or ERROR_TEXT)


@dp.message(F.text.regexp(KEY_RE))
async def on_key(message: Message):
    await _link(message, message.text)


@dp.message(F.text.in_({AUDIO_BTN, HELP_BTN}))
async def on_audio_button(message: Message):
    await message.answer(AUDIO_HELP, reply_markup=DOCTOR_KB)


def _note_keyboard(note_id: int, saved: bool = False) -> InlineKeyboardMarkup:
    first = (InlineKeyboardButton(text="✅ Bazaga saqlandi", callback_data=f"nd:{note_id}") if saved
             else InlineKeyboardButton(text="✅ Bazaga saqlash", callback_data=f"ns:{note_id}"))
    return InlineKeyboardMarkup(inline_keyboard=[[first], [
        InlineKeyboardButton(text="📊 Excel", callback_data=f"nx:{note_id}"),
        InlineKeyboardButton(text="📄 JSON", callback_data=f"nj:{note_id}"),
    ]])


@dp.callback_query(F.data.regexp(r"^ns:\d+$"))
async def on_note_save(cb: CallbackQuery):
    clinic, uid = _ids(cb)
    note_id = int(cb.data.split(":")[1])
    status, data = await _post_json(f"/api/bot/notes/{note_id}/save", {"clinic": clinic, "user_id": uid})
    if status != 200 or not data.get("ok"):
        await cb.answer("Saqlab bo'lmadi — yozuv topilmadi yoki ruxsat yo'q", show_alert=True)
        return
    await cb.answer("Bazaga saqlandi ✅")
    try:
        await cb.message.edit_reply_markup(reply_markup=_note_keyboard(note_id, saved=True))
    except TelegramAPIError:
        pass
    await cb.message.answer(f"✅ Tibbiy yozuv № {note_id} bazaga saqlandi (tasdiqlangan). "
                            "Panelda «Yozuvlar» bo'limida ko'rinadi. Excel yoki JSON kerak bo'lsa — yuqoridagi tugmalar.",
                            reply_markup=DOCTOR_KB)


@dp.callback_query(F.data.regexp(r"^nd:\d+$"))
async def on_note_done(cb: CallbackQuery):
    await cb.answer("Bu yozuv allaqachon bazaga saqlangan.")


async def _scribe(message: Message, file_id: str, mime: str, filename: str):
    """Audio -> backend AI-kotib. Shifokor bo'lmasa (bemor) — odatiy "yozib yuboring" javobi."""
    clinic, uid = _ids(message)
    buf = io.BytesIO()
    try:
        await message.bot.download(file_id, destination=buf)
    except TelegramAPIError:
        await message.answer("Faylni yuklab bo'lmadi (bot uchun 20 MB gacha). Qisqaroq audio yuboring.")
        return
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    wait = await message.answer("⏳ AI-kotib shifokor gaplarini tahlil qilmoqda… (10–30 soniya)")
    try:
        r = await http.post(f"{BACKEND_URL}/api/bot/scribe", headers={"X-Bot-Secret": SECRET},
                            data={"clinic": clinic, "user_id": uid, "mime": mime},
                            files={"audio": (filename, buf.getvalue(), mime)}, timeout=SCRIBE_TIMEOUT)
    except httpx.HTTPError as e:
        log.warning("AI-kotib so'rovi: %s", type(e).__name__)
        await message.answer(ERROR_TEXT)
        return
    finally:
        try:
            await wait.delete()
        except TelegramAPIError:
            pass
    if r.status_code == 403:
        await message.answer(VOICE_TEXT)
        return
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200 or not data.get("ok"):
        await message.answer(data.get("error") or ERROR_TEXT)
        return
    summary = data["summary"]
    if data.get("audio_saved"):
        summary += "\n\n🔒 Audio va matn o'qitish uchun shifrlangan holda saqlandi (klinika sozlamasi)."
    await message.answer(summary, reply_markup=_note_keyboard(data["note_id"]))


@dp.message(F.voice)
async def on_voice(message: Message):
    await _scribe(message, message.voice.file_id, message.voice.mime_type or "audio/ogg", "voice.ogg")


@dp.message(F.audio)
async def on_audio(message: Message):
    a = message.audio
    await _scribe(message, a.file_id, a.mime_type or "audio/mpeg", a.file_name or "audio.mp3")


@dp.message(F.document.mime_type.startswith("audio/"))
async def on_audio_document(message: Message):
    d = message.document
    await _scribe(message, d.file_id, d.mime_type, d.file_name or "audio")


@dp.callback_query(F.data.regexp(r"^n[xj]:\d+$"))
async def on_note_file(cb: CallbackQuery):
    clinic, uid = _ids(cb)
    kind, note_id = cb.data.split(":")
    ext = "xlsx" if kind == "nx" else "json"
    try:
        r = await http.get(f"{BACKEND_URL}/api/bot/notes/{note_id}.{ext}", headers={"X-Bot-Secret": SECRET},
                           params={"clinic": clinic, "user_id": uid})
    except httpx.HTTPError:
        await cb.answer("Texnik nosozlik, qayta urinib ko'ring", show_alert=True)
        return
    if r.status_code != 200:
        await cb.answer("Fayl topilmadi yoki ruxsat yo'q", show_alert=True)
        return
    await cb.answer()
    await cb.message.answer_document(BufferedInputFile(r.content, filename=f"yozuv_{note_id}.{ext}"),
                                     caption=f"Tibbiy yozuv № {note_id} — {'Excel' if ext == 'xlsx' else 'JSON'}")


@dp.message(F.text)
async def on_text(message: Message):
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await message.answer(await ask_backend(message.bot.id, message.from_user.id, message.text))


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
