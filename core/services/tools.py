"""LLM chaqiradigan tool'lar: sxemalar va dispatcher.

Barcha argumentlar shu yerda tekshiriladi. Noto'g'ri argument -> tushunarli xato (dict), hech qachon exception emas.
"""
import datetime as dt
import re
import logging

from django.conf import settings

from core.models import Doctor, Slot, Specialty
from core.services import scheduling

log = logging.getLogger(__name__)

WEEKDAYS_UZ = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]
MANY_FREE_THRESHOLD = 8

TOOL_DECLARATIONS = [
    {
        "name": "save_patient_info",
        "description": (
            "Bemor ismi va/yoki telefonini saqlaydi (telefon tekshiriladi). Bemor ism yoki telefon aytishi bilan chaqir. "
            "Saqlangan ma'lumot keyin 'BEMOR MA'LUMOTI' bo'limida ko'rinadi."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "phone": {"type": "string"}},
        },
    },
    {
        "name": "list_specialties",
        "description": "Klinikadagi mutaxassisliklar ro'yxati (id va nomi). Mutaxassislikni faqat shu ro'yxatdan tanla.",
        "parameters_json_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_required_docs",
        "description": "Mutaxassis qabuliga kerakli hujjatlar.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {"specialty_id": {"type": "integer"}},
            "required": ["specialty_id"],
        },
    },
    {
        "name": "find_free_slots",
        "description": (
            "Berilgan kundagi bo'sh vaqtlar. Bemor aniq soat aytsa, `time` ni ham ber: javobda "
            "`requested_time.free` (bo'shmi) va `requested_time.nearest` (eng yaqin bo'sh vaqtlar) bo'ladi. "
            "`day_status`: many_free | some_free | full | past | not_working_day | too_far."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "specialty_id": {"type": "integer"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "doctor_id": {"type": "integer"},
                "time": {"type": "string", "description": "HH:MM, bemor aytgan soat (ixtiyoriy)"},
            },
            "required": ["specialty_id", "date"],
        },
    },
    {
        "name": "find_next_free_days",
        "description": "from_date dan boshlab bo'sh joyi bor eng yaqin kunlar (kun to'liq band bo'lsa ishlat).",
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "specialty_id": {"type": "integer"},
                "from_date": {"type": "string", "description": "YYYY-MM-DD"},
                "limit": {"type": "integer", "description": "1..10, standart 5"},
            },
            "required": ["specialty_id", "from_date"],
        },
    },
    {
        "name": "prepare_booking",
        "description": (
            "Band qilishni tayyorlaydi (hali band QILMAYDI): slot bo'shligini va telefonni tekshiradi, "
            "summary qaytaradi. Bemordan yakuniy tasdiq so'rashdan OLDIN chaqir."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "slot_id": {"type": "integer"},
                "patient_name": {"type": "string"},
                "phone": {"type": "string"},
            },
            "required": ["slot_id", "patient_name", "phone"],
        },
    },
    {
        "name": "book_slot",
        "description": (
            "Slotni band qiladi. Faqat prepare_booking dan keyin, bemor keyingi xabarida tasdiqlaganda chaqir. "
            "confirmation_required qaytsa — hali band qilinmagan, tasdiq so'ra."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "slot_id": {"type": "integer"},
                "patient_name": {"type": "string"},
                "phone": {"type": "string"},
            },
            "required": ["slot_id", "patient_name", "phone"],
        },
    },
    {
        "name": "cancel_booking",
        "description": "Bemorning eng yaqin faol qabulini bekor qiladi (booking_id yoki telefon bo'yicha). Avval tasdiq so'ra.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {"booking_id": {"type": "integer"}, "phone": {"type": "string"}},
        },
    },
]


class ToolArgError(ValueError):
    pass


def _int(args, key, required=True, lo=1, hi=10**9):
    val = args.get(key)
    if val is None:
        if required:
            raise ToolArgError(f"'{key}' majburiy")
        return None
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    if isinstance(val, str) and val.strip().isdigit():
        val = int(val.strip())
    if not isinstance(val, int) or isinstance(val, bool) or not lo <= val <= hi:
        raise ToolArgError(f"'{key}' {lo}..{hi} oralig'idagi butun son bo'lishi kerak")
    return val


def _date(args, key):
    val = args.get(key)
    try:
        return dt.date.fromisoformat(str(val).strip())
    except (TypeError, ValueError):
        raise ToolArgError(f"'{key}' YYYY-MM-DD formatida bo'lishi kerak")


def _time(args, key):
    val = args.get(key)
    if val is None:
        return None
    try:
        h, m = str(val).strip().split(":")[:2]
        return dt.time(int(h), int(m))
    except (TypeError, ValueError):
        raise ToolArgError(f"'{key}' HH:MM formatida bo'lishi kerak")


def _str(args, key, max_len=150):
    val = args.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ToolArgError(f"'{key}' bo'sh bo'lmasligi kerak")
    if len(val) > max_len:
        raise ToolArgError(f"'{key}' juda uzun")
    return val.strip()


def _specialties(ctx):
    """Faqat shu klinikaning mutaxassisliklari (boshqa klinika ma'lumoti hech qachon ko'rinmaydi)."""
    qs = Specialty.objects.all()
    clinic = ctx.get("clinic")
    return qs.filter(clinic=clinic) if clinic is not None else qs


def _slot_in_clinic(slot_id, ctx):
    qs = Slot.objects.select_related("doctor__specialty")
    clinic = ctx.get("clinic")
    if clinic is not None:
        qs = qs.filter(doctor__specialty__clinic=clinic)
    return qs.filter(id=slot_id).first()


def _specialty(args, ctx):
    sid = _int(args, "specialty_id")
    spec = _specialties(ctx).filter(id=sid).first()
    if spec is None:
        raise ToolArgError("Bunday mutaxassislik yo'q. list_specialties dan foydalan")
    return spec


# --- tool implementatsiyalari ---

def t_list_specialties(args, ctx):
    # Faqat faol shifokori bor mutaxassisliklar (bo'sh mutaxassislikka yozib bo'lmaydi)
    specs = _specialties(ctx).filter(doctors__active=True).distinct()
    if not specs:
        return {"specialties": [], "message": "Hozircha qabul qiladigan shifokor yo'q. Klinika registraturasiga murojaat qilishni ayt."}
    return {"specialties": [{"id": s.id, "name": s.name} for s in specs]}


def t_get_required_docs(args, ctx):
    spec = _specialty(args, ctx)
    return {"specialty": spec.name, "docs": spec.required_docs}


def t_find_free_slots(args, ctx):
    spec = _specialty(args, ctx)
    date = _date(args, "date")
    doctor_id = _int(args, "doctor_id", required=False)
    if doctor_id is not None and not Doctor.objects.filter(id=doctor_id, specialty=spec).exists():
        raise ToolArgError("Bu shifokor tanlangan mutaxassislikka tegishli emas")
    req_time = _time(args, "time")
    now = scheduling.local_now(ctx.get("now"))

    result = {"date": date.isoformat(), "weekday": WEEKDAYS_UZ[date.weekday()], "specialty": spec.name}
    if date < now.date():
        return {**result, "day_status": "past", "free_count": 0, "slots": []}
    if scheduling.is_too_far(date, now):
        return {**result, "day_status": "too_far", "free_count": 0, "slots": [],
                "message": f"Faqat {scheduling.BOOKING_HORIZON_DAYS} kun oldinga yozish mumkin"}
    if not scheduling.specialty_works_on(spec.id, date):
        return {**result, "day_status": "not_working_day", "free_count": 0, "slots": [],
                "next_free_days": scheduling.find_next_free_days(spec.id, date, limit=3, now=now)}

    slots = scheduling.find_free_slots(spec.id, date, doctor_id=doctor_id, now=now)
    if not slots:
        status = "full"
    elif len(slots) >= MANY_FREE_THRESHOLD:
        status = "many_free"
    else:
        status = "some_free"
    result.update({"day_status": status, "free_count": len(slots), "slots": slots})
    if status == "full":
        result["next_free_days"] = scheduling.find_next_free_days(
            spec.id, date + dt.timedelta(days=1), limit=3, now=now
        )
    if req_time is not None:
        match = [s for s in slots if s["time"] == req_time.strftime("%H:%M")]
        result["requested_time"] = {
            "time": req_time.strftime("%H:%M"),
            "free": bool(match),
            "within_working_hours": scheduling.specialty_hours_contain(spec.id, req_time),
            "slot": match[0] if match else None,
            "nearest": [] if match else scheduling.nearest_slots(slots, req_time),
        }
    return result


def t_find_next_free_days(args, ctx):
    spec = _specialty(args, ctx)
    from_date = _date(args, "from_date")
    limit = _int(args, "limit", required=False, lo=1, hi=10) or 5
    days = scheduling.find_next_free_days(spec.id, from_date, limit=limit, now=ctx.get("now"))
    for d in days:
        d["weekday"] = WEEKDAYS_UZ[dt.date.fromisoformat(d["date"]).weekday()]
    return {"specialty": spec.name, "days": days}


def _request_confirmation(conv, slot_id, name, phone, ctx):
    """Birinchi book_slot chaqiruvi: slotni tekshiradi va bemordan tasdiq so'rashni talab qiladi."""
    try:
        phone = scheduling.normalize_phone(phone)
    except scheduling.PhoneError:
        return {"ok": False, "error": "invalid_phone"}
    slot = _slot_in_clinic(slot_id, ctx)
    if slot is None:
        return {"ok": False, "error": "slot_not_found"}
    now = scheduling.local_now(ctx.get("now"))
    free = [s for s in scheduling.find_free_slots(slot.doctor.specialty_id, slot.date, slot.doctor_id, now=now)
            if s["slot_id"] == slot_id]
    if not free:
        return {"ok": False, "error": "slot_taken"}
    conv.pending_slot_id = slot_id
    conv.pending_user_msg_id = ctx.get("user_msg_id")
    conv.patient_name, conv.patient_phone = name[:150], phone
    conv.save(update_fields=["pending_slot_id", "pending_user_msg_id", "patient_name", "patient_phone"])
    return {
        "ok": False,
        "error": "confirmation_required",
        "message": "Hali band qilinmadi. Bemorga quyidagini aytib, tasdiq so'ra; 'ha' desa, book_slot ni qayta chaqir.",
        "summary": {
            "patient_name": name, "phone": phone, "doctor": slot.doctor.full_name,
            "specialty": slot.doctor.specialty.name, "date": slot.date.isoformat(),
            "weekday": WEEKDAYS_UZ[slot.date.weekday()], "time": slot.start_time.strftime("%H:%M"),
        },
    }


def t_save_patient_info(args, ctx):
    conv = ctx.get("conversation")
    if conv is None:
        raise ToolArgError("Suhbat konteksti yo'q")
    name, phone = args.get("name"), args.get("phone")
    if not name and not phone:
        raise ToolArgError("name yoki phone kerak")
    fields = []
    if name:
        conv.patient_name = _str(args, "name")
        fields.append("patient_name")
    if phone:
        try:
            conv.patient_phone = scheduling.normalize_phone(_str(args, "phone", max_len=30))
        except scheduling.PhoneError:
            return {"ok": False, "error": "invalid_phone", "message": "Raqam noto'g'ri, qayta so'ra (namuna: +998 90 123 45 67)"}
        fields.append("patient_phone")
    conv.save(update_fields=fields)
    return {"ok": True, "name": conv.patient_name or None, "phone": conv.patient_phone or None}


def t_prepare_booking(args, ctx):
    slot_id = _int(args, "slot_id")
    name = _str(args, "patient_name")
    phone = _str(args, "phone", max_len=30)
    conv = ctx.get("conversation")
    if conv is None:
        raise ToolArgError("Suhbat konteksti yo'q")
    r = _request_confirmation(conv, slot_id, name, phone, ctx)
    if r["error"] == "confirmation_required":
        return {"ok": True, "summary": r["summary"],
                "message": "Bemorga summary ni aytib, tasdiq so'ra. Tasdiqlasa book_slot chaqir."}
    return r


# Faqat rozilik bildiradigan so'zlar ("ha, lekin 10:00 da" kabi shartli javob rozilik EMAS)
AFFIRM_CORE = {
    "ha", "haa", "xa", "xaa", "mayli", "roziman", "tasdiqlayman", "albatta", "ok", "okey", "xop", "xo'p",
    "bo'ladi", "boladi", "yozing", "yozavering", "ҳа", "ха", "майли", "розиман", "бўлади", "да", "конечно",
    "хорошо", "давайте", "давай", "ок", "yes",
}
AFFIRM_EXTRA = {"yozib", "qo'ying", "qoying", "iltimos", "rahmat", "to'g'ri", "togri", "ha-ha", "bo'pti",
                "пожалуйста", "спасибо", "запишите", "ёзинг", "ёзиб", "қўйинг"}


def is_affirmative(text):
    words = re.findall(r"[\w'ʻ‘’-]+", (text or "").lower().replace("ʻ", "'").replace("‘", "'").replace("’", "'"))
    if not words or len(words) > 6:
        return False
    return any(w in AFFIRM_CORE for w in words) and all(w in AFFIRM_CORE or w in AFFIRM_EXTRA for w in words)


def _confirmed_in_text(slot_id, ctx):
    """Model oldingi xabarida AYNAN shu vaqtni aytib savol bergan, bemor esa keyingi xabarida "ha" degan."""
    question = (ctx.get("last_model_text") or "").strip()
    answer = ctx.get("user_text") or ""
    if not question.endswith("?") or not is_affirmative(answer):
        return False
    slot = _slot_in_clinic(slot_id, ctx)
    return slot is not None and slot.start_time.strftime("%H:%M") in question


def t_book_slot(args, ctx):
    slot_id = _int(args, "slot_id")
    name = _str(args, "patient_name")
    phone = _str(args, "phone", max_len=30)

    conv = ctx.get("conversation")
    if conv is not None:  # bemor tasdig'i kodda majburiy
        confirmed = (conv.pending_slot_id == slot_id and conv.pending_user_msg_id != ctx.get("user_msg_id"))             or _confirmed_in_text(slot_id, ctx)
        if not confirmed:
            return _request_confirmation(conv, slot_id, name, phone, ctx)
        conv.pending_slot_id = conv.pending_user_msg_id = None
        conv.save(update_fields=["pending_slot_id", "pending_user_msg_id"])

    slot = _slot_in_clinic(slot_id, ctx)
    if slot is None:
        return {"ok": False, "error": "slot_not_found"}
    r = scheduling.book_slot(slot_id, name, phone, channel=ctx.get("channel", "web"), now=ctx.get("now"))
    if r["ok"]:
        spec = slot.doctor.specialty
        clinic = ctx.get("clinic")
        r["weekday"] = WEEKDAYS_UZ[dt.date.fromisoformat(r["date"]).weekday()]
        r["address"] = (clinic.address if clinic is not None and clinic.address else settings.CLINIC_ADDRESS)
        r["docs"] = spec.required_docs if spec else ""
        log.info("Booking #%s: slot=%s phone=%s", r["booking_id"], slot_id, scheduling.mask_phone(r["phone"]))
    return r


def t_cancel_booking(args, ctx):
    booking_id = _int(args, "booking_id", required=False)
    phone = args.get("phone")
    if booking_id is None and not phone:
        raise ToolArgError("booking_id yoki phone kerak")
    return scheduling.cancel_booking(booking_id=booking_id, phone=phone, now=ctx.get("now"), clinic=ctx.get("clinic"))


TOOLS = {
    "save_patient_info": t_save_patient_info,
    "list_specialties": t_list_specialties,
    "get_required_docs": t_get_required_docs,
    "find_free_slots": t_find_free_slots,
    "find_next_free_days": t_find_next_free_days,
    "prepare_booking": t_prepare_booking,
    "book_slot": t_book_slot,
    "cancel_booking": t_cancel_booking,
}


def dispatch(name, args, ctx=None):
    """Tool chaqiruvini bajaradi. Har doim dict qaytaradi."""
    ctx = ctx or {}
    fn = TOOLS.get(name)
    if fn is None:
        return {"ok": False, "error": "unknown_tool", "message": f"'{name}' degan tool yo'q"}
    if not isinstance(args, dict):
        return {"ok": False, "error": "invalid_arguments", "message": "Argumentlar obyekt bo'lishi kerak"}
    try:
        return fn(args, ctx)
    except ToolArgError as e:
        return {"ok": False, "error": "invalid_arguments", "message": str(e)}
    except Exception:  # noqa: BLE001 — model xatosi serverni yiqitmasin
        log.exception("Tool %s xatosi", name)
        return {"ok": False, "error": "internal_error", "message": "Ichki xato"}
