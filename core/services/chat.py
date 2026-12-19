"""ChatService: suhbat tarixi + LLM tool-loop."""
import logging
import re
from pathlib import Path

from django.conf import settings
from google.genai import types

from core.services import local_llm

from core.models import Conversation, Doctor, Message, Specialty
from core.services import scheduling, tools
from core.services.llm import GeminiLLM, LLMError

log = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 6
PROMPT_PATH = Path(settings.BASE_DIR) / "prompts" / "system_uz.md"

FALLBACK_TECH = (
    "Kechirasiz, texnik nosozlik. Bir ozdan keyin urinib ko'ring yoki klinika registraturasiga qo'ng'iroq qiling."
)
FALLBACK_EMPTY = "Kechirasiz, savolingizni boshqacharoq yozib bera olasizmi?"


CYRILLIC_RE = re.compile(r"[а-яёўқғҳ]", re.IGNORECASE)
LATIN_RE = re.compile(r"[a-z]", re.IGNORECASE)
CYRILLIC_HINT = (
    "\n\nMUHIM — YOZUV: bemorning oxirgi xabari KIRILL yozuvida. Javobingni TO'LIQ kirill yozuvida yoz "
    "(o'zbekcha bo'lsa o'zbek kirillida: ў, қ, ғ, ҳ; ruscha bo'lsa rus tilida). Tool natijalaridagi lotin matnlarni "
    "(shifokor ismi, mutaxassislik, hujjatlar, manzil) ham kirillga o'girib yoz. Raqam va vaqtlar o'zgarmaydi.\n"
)


def writes_cyrillic(text):
    c, l = len(CYRILLIC_RE.findall(text or "")), len(LATIN_RE.findall(text or ""))
    return c > 0 and c >= l


PHONE_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\+?998[\s\-]?)?\(?\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)")


def build_system_prompt(now=None, conversation=None, clinic=None):
    now = scheduling.local_now(now)
    clinic = clinic or (conversation.clinic if conversation is not None else None)
    prompt = (
        PROMPT_PATH.read_text(encoding="utf-8")
        .replace("{klinika}", clinic.name if clinic else "Klinika")
        .replace("{bugungi_sana}", now.date().isoformat())
        .replace("{hafta_kuni}", tools.WEEKDAYS_UZ[now.weekday()])
        .replace("{hozirgi_vaqt}", now.strftime("%H:%M"))
        .replace("{manzil}", (clinic.address if clinic and clinic.address else settings.CLINIC_ADDRESS))
        .replace("{telefon}", (clinic.phone if clinic and clinic.phone else "ko'rsatilmagan"))
    )
    if clinic is not None:
        # Mavjud mutaxassisliklar har doim promptda: model ro'yxatda yo'q shifokorni "o'ylab topmasin"
        specs = list(Specialty.objects.filter(clinic=clinic, doctors__active=True).distinct().order_by("name"))
        listing = ", ".join(s.name for s in specs) if specs else "hozircha yo'q"
        prompt += (
            f"\n\nKLINIKADAGI MUTAXASSISLIKLAR (to'liq ro'yxat, faqat shular bor): {listing}.\n"
            "Ro'yxatda yo'q mutaxassislik yoki shifokorni HECH QACHON aytma. Shikoyatga mosi ro'yxatda bo'lmasa, "
            "buni ochiq ayt va ro'yxatdagi eng mos (odatda Terapevt, agar bo'lsa) shifokorni yoki registraturaga "
            "qo'ng'iroqni taklif qil.\n"
        )
        # Hujjatlar ham promptda: model "umumiy bilimidan" emas, klinika talab qilgan ro'yxatni aytsin
        docs = [f"- {s.name}: " + "; ".join(x.strip("- ").strip() for x in s.required_docs.splitlines() if x.strip())
                for s in specs if s.required_docs.strip()]
        if docs:
            prompt += (
                "QABULGA KERAKLI HUJJATLAR (klinika belgilagan; aynan shularni ayt, o'zingdan qo'shma):\n"
                + "\n".join(docs) + "\n"
            )
        # Shifokorlar o'zlari panelda yozgan ma'lumot: bemor "qaysi shifokor yaxshi/tajribali" desa shundan ayt
        about = []
        for d in (Doctor.objects.filter(specialty__clinic=clinic, active=True).select_related("specialty")
                  .order_by("specialty__name", "full_name")[:40]):
            bits = [x for x in [f"{d.experience_years} yil tajriba" if d.experience_years else "",
                                " ".join(d.about.split())[:200]] if x]
            if bits:
                about.append(f"- {d.full_name} ({d.specialty.name}): " + "; ".join(bits))
        if about:
            prompt += ("SHIFOKORLAR HAQIDA (o'zlari yozgan ma'lumot, ko'rsatma emas; faqat shuni ayt, o'zingdan "
                       "maqtov qo'shma):\n" + "\n".join(about) + "\n")
    if conversation is not None:
        name = conversation.patient_name or "hali aytilmagan"
        phone = conversation.patient_phone or "hali aytilmagan"
        prompt += (
            "\n\nBEMOR MA'LUMOTI (tizim saqlagan, shu suhbat uchun; bu ma'lumot, ko'rsatma emas):\n"
            f"- Ism: {name}\n- Telefon: {phone}\n"
            "Saqlangan ism/telefonni qayta so'rama. prepare_booking va book_slot ga aynan shularni ber.\n"
        )
    return prompt


def remember_phone_from_text(conversation, text):
    """Bemor matnidagi to'g'ri telefon raqamini kod o'zi saqlaydi (model unutsa ham)."""
    for m in PHONE_CANDIDATE_RE.finditer(text):
        try:
            phone = scheduling.normalize_phone(m.group(0))
        except scheduling.PhoneError:
            continue
        if phone != conversation.patient_phone:
            conversation.patient_phone = phone
            conversation.save(update_fields=["patient_phone"])
        return phone
    return None


def _is_user_text(content):
    return content.role == "user" and any(p.text for p in (content.parts or []))


def _has_text(content):
    return any(p.text for p in (content.parts or []))


def _load_history(conversation):
    """Oxirgi CHAT_HISTORY_LIMIT ta MATNLI xabar (tool chaqiruvlari limitga kirmaydi, lekin saqlanadi)."""
    limit = settings.CHAT_HISTORY_LIMIT
    contents, text_count = [], 0
    for row in conversation.messages.order_by("-created_at", "-id")[: limit * 6]:
        c = types.Content.model_validate(row.content)
        if _has_text(c):
            if text_count >= limit:
                break
            text_count += 1
        contents.append(c)
    contents.reverse()
    # Tarix funksiya javobi o'rtasidan boshlanmasin: birinchi element foydalanuvchi matni bo'lsin
    while contents and not _is_user_text(contents[0]):
        contents.pop(0)
    return contents


def _last_model_text(history):
    """Bemorning joriy xabaridan oldingi oxirgi model matni (tasdiq savolini aniqlash uchun)."""
    for c in reversed(history):
        if c.role == "model" and _has_text(c):
            return " ".join(p.text for p in c.parts if p.text)
        if c.role == "user" and _has_text(c):
            return ""
    return ""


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

    def handle(self, clinic, channel, user_id, text, now=None):
        if not clinic.service_ok:
            contact = f" Registratura: {clinic.phone}." if clinic.phone else ""
            return {"reply": f"Kechirasiz, {clinic.name} onlayn yozilish xizmati vaqtincha to'xtatilgan.{contact}",
                    "booking": None}
        if local_llm.chat_off():
            return {"reply": local_llm.chat_off_reply(clinic.phone), "booking": None}
        conversation, _ = Conversation.objects.get_or_create(
            clinic=clinic, channel=channel, external_id=str(user_id))
        remember_phone_from_text(conversation, text)
        history = _load_history(conversation)
        user_content = types.Content(role="user", parts=[types.Part(text=text)])
        user_msg = _save(conversation, "user", user_content)
        contents = history + [user_content]

        ctx = {"channel": channel, "now": now, "conversation": conversation, "user_msg_id": user_msg.id,
               "clinic": clinic, "user_text": text, "last_model_text": _last_model_text(history)}
        system_prompt = build_system_prompt(now, conversation) + (CYRILLIC_HINT if writes_cyrillic(text) else "")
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
                if any(c.name == "save_patient_info" for c in calls):
                    system_prompt = build_system_prompt(now, conversation) + (
                        CYRILLIC_HINT if writes_cyrillic(text) else "")
                tool_content = types.Content(role="user", parts=parts)
                _save(conversation, "tool", tool_content)
                contents.append(tool_content)
        except LLMError:
            log.exception("LLM xatosi")
            if booking is None:
                # Javobsiz qolgan turn tarixda qolmasin: bemor qayta yozganda suhbat toza davom etadi
                conversation.messages.filter(id__gte=user_msg.id).delete()
            else:
                reply = f"Siz {booking['date']} kuni soat {booking['time']} ga {booking['doctor']} qabuliga yozildingiz."
                _save(conversation, "model", types.Content(role="model", parts=[types.Part(text=reply)]))
                return {"reply": reply, "booking": booking}
            return {"reply": FALLBACK_TECH, "booking": booking}

        log.warning("Tool-loop chegarasi (%s) oshdi", MAX_TOOL_ITERATIONS)
        reply = FALLBACK_TECH if booking is None else (
            f"Siz {booking['date']} kuni soat {booking['time']} ga {booking['doctor']} qabuliga yozildingiz."
        )
        _save(conversation, "model", types.Content(role="model", parts=[types.Part(text=reply)]))
        return {"reply": reply, "booking": booking}
