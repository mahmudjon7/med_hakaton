"""ChatService: suhbat tarixi + LLM tool-loop."""
import logging
from pathlib import Path

from django.conf import settings
from google.genai import types

from core.models import Conversation, Message
from core.services import scheduling, tools
from core.services.llm import GeminiLLM, LLMError

log = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 6
PROMPT_PATH = Path(settings.BASE_DIR) / "prompts" / "system_uz.md"

FALLBACK_TECH = (
    "Kechirasiz, texnik nosozlik. Bir ozdan keyin urinib ko'ring yoki klinika registraturasiga qo'ng'iroq qiling."
)
FALLBACK_EMPTY = "Kechirasiz, savolingizni boshqacharoq yozib bera olasizmi?"


def build_system_prompt(now=None):
    now = scheduling.local_now(now)
    return (
        PROMPT_PATH.read_text(encoding="utf-8")
        .replace("{bugungi_sana}", now.date().isoformat())
        .replace("{hafta_kuni}", tools.WEEKDAYS_UZ[now.weekday()])
        .replace("{hozirgi_vaqt}", now.strftime("%H:%M"))
        .replace("{manzil}", settings.CLINIC_ADDRESS)
    )


def _is_user_text(content):
    return content.role == "user" and any(p.text for p in (content.parts or []))


def _load_history(conversation):
    rows = list(conversation.messages.order_by("-created_at", "-id")[: settings.CHAT_HISTORY_LIMIT])
    rows.reverse()
    contents = [types.Content.model_validate(r.content) for r in rows]
    # Tarix funksiya javobi o'rtasidan boshlanmasin: birinchi element foydalanuvchi matni bo'lsin
    while contents and not _is_user_text(contents[0]):
        contents.pop(0)
    return contents


def _save(conversation, role, content):
    return Message.objects.create(
        conversation=conversation, role=role, content=content.model_dump(mode="json", exclude_none=True)
    )


class ChatService:
    def __init__(self, llm=None):
        self._llm = llm

    @property
    def llm(self):
        if self._llm is None:
            self._llm = GeminiLLM()
        return self._llm

    def handle(self, channel, user_id, text, now=None):
        conversation, _ = Conversation.objects.get_or_create(channel=channel, external_id=str(user_id))
        history = _load_history(conversation)
        user_content = types.Content(role="user", parts=[types.Part(text=text)])
        user_msg = _save(conversation, "user", user_content)
        contents = history + [user_content]

        ctx = {"channel": channel, "now": now, "conversation": conversation, "user_msg_id": user_msg.id}
        system_prompt = build_system_prompt(now)
        booking = None

        try:
            for _ in range(MAX_TOOL_ITERATIONS):
                resp = self.llm.generate(contents, system_prompt)
                candidate = resp.candidates[0].content if resp.candidates else None
                calls = resp.function_calls or []

                if not calls:
                    reply = (resp.text or "").strip()
                    if reply and candidate is not None:
                        _save(conversation, "model", candidate)  # thought_signature saqlanadi
                    else:
                        reply = reply or FALLBACK_EMPTY
                        _save(conversation, "model", types.Content(role="model", parts=[types.Part(text=reply)]))
                    return {"reply": reply, "booking": booking}

                model_content = candidate or types.Content(
                    role="model", parts=[types.Part(function_call=c) for c in calls]
                )
                _save(conversation, "model", model_content)
                contents.append(model_content)

                parts = []
                for call in calls:
                    result = tools.dispatch(call.name, dict(call.args or {}), ctx)
                    log.info("tool %s -> %s", call.name, result.get("error", "ok"))
                    if call.name == "book_slot" and result.get("ok"):
                        booking = {k: result[k] for k in ("booking_id", "doctor", "specialty", "date", "time")}
                    parts.append(types.Part.from_function_response(name=call.name, response={"result": result}))
                tool_content = types.Content(role="user", parts=parts)
                _save(conversation, "tool", tool_content)
                contents.append(tool_content)
        except LLMError:
            log.exception("LLM xatosi")
            return {"reply": FALLBACK_TECH, "booking": booking}

        log.warning("Tool-loop chegarasi (%s) oshdi", MAX_TOOL_ITERATIONS)
        reply = FALLBACK_TECH if booking is None else (
            f"Siz {booking['date']} kuni soat {booking['time']} ga {booking['doctor']} qabuliga yozildingiz."
        )
        _save(conversation, "model", types.Content(role="model", parts=[types.Part(text=reply)]))
        return {"reply": reply, "booking": booking}
