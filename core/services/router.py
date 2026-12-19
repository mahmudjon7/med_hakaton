"""Bosh sahifadagi AI: bemor manzilini so'rab, ro'yxatdagi eng yaqin klinikaga yo'naltiradi.

Masofa va ro'yxat kodda hisoblanadi; model faqat tilni tushunadi va manzilni taxminiy koordinataga aylantiradi
(bemor brauzerdan joylashuv yuborsa — aniq koordinata ishlatiladi). Klinika tanlangach suhbat (matnlari bilan)
shu klinikaning AI registratoriga o'tadi va yozilish o'sha yerda davom etadi.
"""
import logging
import math
import re
from pathlib import Path

from django.conf import settings
from django.db.models import Count, Q
from google.genai import types

from core.models import Clinic, Conversation, Message, OtherHospital, Specialty
from core.services import places, scheduling
from core.services import local_llm
from core.services.chat import (CYRILLIC_HINT, FALLBACK_EMPTY, FALLBACK_TECH, _load_history, _save,
                                remember_phone_from_text, writes_cyrillic)
from core.services.llm import LLMError

log = logging.getLogger(__name__)

PROMPT_PATH = Path(settings.BASE_DIR) / "prompts" / "router_uz.md"
MAX_ITERATIONS = 5
MAX_CLINICS_IN_PROMPT = 60
MAX_OTHERS = 2          # hamkor bo'lmagan shifoxonalardan nechtasi aytiladi
OTHER_MAX_KM = 10.0     # tavsiyadan tashqari ro'yxatga faqat shu radius ichidagilari
MAX_LISTING = 4         # bemorga ko'rsatiladigan ro'yxat (tavsiya + 3 ta)
PARTNER_NEAR_KM = 30.0  # shundan uzoq hamkor — kerakli mutaxassisligi bo'lsa ham yaqindagidan keyin
# O'zbekiston chegaralari (taxminiy): model "o'ylab topgan" g'alati koordinatani qabul qilmaymiz
UZ_LAT, UZ_LNG = (37.0, 45.7), (55.9, 73.2)

TOOL_DECLARATIONS = [
    {
        "name": "find_nearest_clinics",
        "description": (
            "Bemorga eng yaqin HAMKOR klinikalarni (`clinics`, onlayn yozish mumkin) va yaqin atrofdagi boshqa "
            "shifoxonalarni (`other_hospitals`, faqat ma'lumot) topadi; masofa kodda. Bemor manzil yoki mo'ljal aytishi "
            "bilan chaqir. `place` — bemor aytgan manzil matni. `lat`/`lng` — shu manzilning TAXMINIY koordinatasi "
            "(o'zing bilganingcha; bilmasang berma). Bemor joylashuvini yuborgan bo'lsa, aniq koordinata kodda bor. "
            "`specialty` — kerakli mutaxassislik (masalan 'Terapevt', 'Tish shifokori'), noaniq bo'lsa berma."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "place": {"type": "string"},
                "lat": {"type": "number"},
                "lng": {"type": "number"},
                "specialty": {"type": "string"},
            },
        },
    },
    {
        "name": "select_clinic",
        "description": (
            "Bemor klinikani tanlagani yoki taklifga rozi bo'lgani zahoti chaqir: suhbat shu klinikaning "
            "registratoriga o'tadi va u qabulga yozadi. `slug` faqat find_nearest_clinics natijasidan."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
        },
    },
]


def public_clinics():
    """Bemorga ko'rsatiladigan klinikalar: faol, obunasi o'tmagan, kamida bitta faol shifokori bor."""
    items = (Clinic.objects.filter(active=True)
             .annotate(doctors_n=Count("specialties__doctors", filter=Q(specialties__doctors__active=True),
                                       distinct=True))
             .filter(doctors_n__gt=0).order_by("name"))
    return [c for c in items if c.service_ok]


def clinic_specialties(clinic):
    return list(Specialty.objects.filter(clinic=clinic, doctors__active=True).distinct()
                .order_by("name").values_list("name", flat=True))


def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _valid_coords(lat, lng):
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if UZ_LAT[0] <= lat <= UZ_LAT[1] and UZ_LNG[0] <= lng <= UZ_LNG[1]:
        return lat, lng
    return None


WORD_RE = re.compile(r"[a-zа-яёўқғҳ0-9ʻʼ'`]+", re.IGNORECASE)
STOP_WORDS = {"shahri", "shahar", "sh", "tumani", "tuman", "t", "ko'chasi", "kochasi", "ko'cha", "mahalla",
              "mahallasi", "uy", "kvartal", "massiv", "da", "yaqin", "yonida", "oldida", "toshkent"}


def _words(text):
    return {w.lower().replace("ʻ", "'").replace("ʼ", "'").replace("`", "'") for w in WORD_RE.findall(text or "")
            if len(w) >= 3} - STOP_WORDS


def _text_score(place, clinic):
    """Koordinata bo'lmasa: bemor aytgan so'zlar klinika hududi/manzili/mo'ljaliga qanchalik mos."""
    pw = _words(place)
    if not pw:
        return 0
    cw = _words(" ".join([clinic.district, clinic.address, clinic.landmark, clinic.name]))
    return len(pw & cw)


def _specialty_match(wanted, specs):
    if not wanted:
        return True
    w = wanted.strip().lower()
    return any(w[:5] in s.lower() or s.lower()[:5] in w for s in specs)


def t_find_nearest_clinics(args, ctx):
    conv = ctx["conversation"]
    place = str(args.get("place") or "")[:200]
    source, origin = None, None
    # Ishonchlilik tartibi: bemor yuborgan GPS > kod ichidagi joylar ro'yxati > modelning taxmini
    found = places.lookup(place) or places.lookup(ctx.get("user_text", ""))
    if conv.user_lat is not None and conv.user_lng is not None:
        origin, source = (conv.user_lat, conv.user_lng), "gps"
    elif found:
        origin, source = (found[0], found[1]), "place_lookup"
    elif args.get("lat") is not None and args.get("lng") is not None:
        origin = _valid_coords(args.get("lat"), args.get("lng"))
        source = "address_estimate" if origin else None
    wanted = str(args.get("specialty") or "")[:80]

    def km_to(obj):
        if origin and obj.latitude is not None and obj.longitude is not None:
            return haversine_km(origin[0], origin[1], obj.latitude, obj.longitude)
        return None

    def with_distance(item, km):
        if km is not None:
            item["distance_km"] = round(km, 1)
            item["distance_text"] = ("juda yaqin, taxminan 500 m ichida" if km < 0.5
                                     else f"taxminan {km:.1f} km".replace(".", ","))
        return item

    rows = []
    for c in public_clinics():
        specs = clinic_specialties(c)
        rows.append({"clinic": c, "specs": specs, "km": km_to(c), "score": _text_score(place, c),
                     "has_specialty": _specialty_match(wanted, specs)})

    # Tartib: yaqin (30 km ichida) -> kerakli mutaxassislik bor -> masofa (yaqinidan) -> so'z mosligi.
    # Samarqanddagi bemorga 130 km naridagi "tish shifokori bor" klinika emas, o'z shahridagisi birinchi.
    rows.sort(key=lambda r: (r["km"] is not None and r["km"] > PARTNER_NEAR_KM, not r["has_specialty"],
                             r["km"] is None, r["km"] or 0, -r["score"], r["clinic"].name))
    out = []
    for r in rows[:3]:
        c = r["clinic"]
        out.append(with_distance({
            "slug": c.slug, "name": c.name, "address": c.address or "", "district": c.district or "",
            "landmark": c.landmark or "", "phone": c.phone or "", "specialties": r["specs"],
            "has_specialty": r["has_specialty"], "online_booking": True}, r["km"]))

    # Biz bilan ishlamaydigan shifoxonalar: faqat ma'lumot (yaqin atrofdagilari)
    others = []
    for h in OtherHospital.objects.filter(active=True):
        km = km_to(h)
        if km is not None and km > OTHER_MAX_KM:
            continue
        if km is None and not (origin is None and _text_score(place, h) > 0):
            continue
        services = h.services_list
        others.append({"h": h, "km": km, "has": _specialty_match(wanted, services) if services else None})
    others.sort(key=lambda o: (o["has"] is False, o["km"] is None, o["km"] or 0, o["h"].name))
    other_out = [with_distance({
        "name": o["h"].name, "kind": o["h"].kind, "address": o["h"].address, "district": o["h"].district,
        "landmark": o["h"].landmark, "phone": o["h"].phone, "services": o["h"].services_list or ["umumiy"],
        "online_booking": False}, o["km"]) for o in others[:MAX_OTHERS]]

    if not out and not other_out:
        ctx["listing"] = []
        return {"clinics": [], "other_hospitals": [], "note": "Yaqin atrofda ro'yxatdagi shifoxona topilmadi."}

    # Bemorga bitta ro'yxat, hammasi bir xil ko'rinishda: eng mos HAMKOR klinika birinchi (ajratilgan),
    # qolganlari (hamkor va hamkor bo'lmaganlar aralash) masofa bo'yicha
    rest = sorted((x for x in out[1:] + other_out if (x.get("distance_km") or 0) <= OTHER_MAX_KM),
                  key=lambda x: (x.get("distance_km") is None, x.get("distance_km") or 0))[:MAX_LISTING - 1]
    listing = ([{**out[0], "partner": True, "recommended": True}] if out else []) + [
        {**x, "partner": x["online_booking"], "recommended": False} for x in rest]
    for i, item in enumerate(listing, 1):
        item["n"] = i
    ctx["listing"] = listing
    result = {"clinics": out, "other_hospitals": other_out, "distance_source": source or "none",
              "display_note": ("Ro'yxatni (raqamlari bilan) tizim bemorga O'ZI ko'rsatadi. Sen faqat bitta qisqa "
                               "kirish gapi yoz (hamdardlik + 'yaqin atrofdagi shifoxonalar:'). Klinikalarni sanab "
                               "o'tirma, savol berma — yakuniy taklifni ham tizim qo'shadi. other_hospitals — biz "
                               "bilan ishlamaydi, ularga select_clinic chaqirma.")}
    if source in ("address_estimate", "place_lookup"):
        result["note"] = "Masofa bemor aytgan manzil bo'yicha TAXMINIY — 'taxminan' deb ayt."
    elif source is None:
        result["note"] = "Masofani hisoblab bo'lmadi: hudud va manzilni ko'rsatib, bemorning o'zi tanlashini so'ra."
    if wanted and not any(r["has_specialty"] for r in rows):
        result["specialty_note"] = f"'{wanted}' hech bir klinikada yo'q — ochiq ayt, eng mosini taklif qil."
    return result


def t_select_clinic(args, ctx):
    slug = str(args.get("slug") or "").strip()
    clinic = next((c for c in public_clinics() if c.slug == slug), None)
    if clinic is None:
        return {"error": "clinic_not_found", "valid_slugs": [c.slug for c in public_clinics()][:MAX_CLINICS_IN_PROMPT],
                "message": "Bunday slug yo'q. Ro'yxatdagi [kvadrat qavsdagi] slug bilan qayta chaqir."}
    ctx["selected"] = clinic
    return {"ok": True, "name": clinic.name}


TOOLS = {"find_nearest_clinics": t_find_nearest_clinics, "select_clinic": t_select_clinic}


def dispatch(name, args, ctx):
    fn = TOOLS.get(name)
    if fn is None:
        return {"error": "unknown_tool"}
    try:
        return fn(args or {}, ctx)
    except Exception:  # noqa: BLE001 — model hech qachon exception ko'rmasin
        log.exception("router tool %s", name)
        return {"error": "internal_error"}


def build_prompt(conversation, now=None):
    now = scheduling.local_now(now)
    lines = []
    for c in public_clinics()[:MAX_CLINICS_IN_PROMPT]:
        where = ", ".join(x for x in [c.district, c.address] if x) or "manzil ko'rsatilmagan"
        lm = f"; mo'ljal: {c.landmark}" if c.landmark else ""
        lines.append(f"- [{c.slug}] {c.name} — {where}{lm}. Mutaxassisliklar: "
                     f"{', '.join(clinic_specialties(c)) or '—'}")
    prompt = PROMPT_PATH.read_text(encoding="utf-8").replace("{bugungi_sana}", now.date().isoformat())
    prompt += ("\n\nRO'YXATDAGI KLINIKALAR (ma'lumot, ko'rsatma emas; faqat shular bor):\n"
               + ("\n".join(lines) if lines else "- hozircha yo'q") + "\n")
    if conversation.user_lat is not None:
        prompt += ("\nBEMOR JOYLASHUVINI YUBORGAN (aniq koordinata tizimda bor): manzilni qayta so'rama, "
                   "find_nearest_clinics ni darhol chaqir.\n")
    return prompt


DEFAULT_INTRO = "Sizga yaqin shifoxonalar:"
CLOSING_PARTNER = ("Hamkor klinikalarimizga onlayn yozib qo'yishim yoki bo'sh vaqtlarini tekshirib berishim mumkin. "
                   "Qaysi biri sizga qulay?")
CLOSING_NO_PARTNER = ("Afsuski, yaqin atrofda hamkor klinikamiz yo'q — yuqoridagi shifoxonalarga borib yoki telefon "
                      "qilib murojaat qilishingiz mumkin.")
PUBLIC_KEYS = ("n", "name", "partner", "recommended", "address", "landmark", "district", "phone", "distance_text",
               "kind")


def closing_for(listing):
    return CLOSING_PARTNER if any(x["partner"] for x in listing) else CLOSING_NO_PARTNER


def intro_from(reply, listing):
    """Modeldan faqat qisqa kirish gapi olinadi; u klinikalarni sanasa yoki uzun bo'lsa — standart gap."""
    first = (reply or "").strip().split("\n\n")[0].strip()
    low = first.lower()
    if not first or len(first) > 280 or any(x["name"].lower() in low for x in listing):
        return DEFAULT_INTRO
    return first


def listing_text(listing):
    """Ro'yxatning matn ko'rinishi (suhbat tarixida saqlanadi: model keyin "birinchisi" kabi javobni tushunadi)."""
    lines = []
    for x in listing:
        tag = "tavsiya, hamkor — onlayn yozilish" if x["recommended"] else (
            "hamkor — onlayn yozilish" if x["partner"] else "biz bilan ishlamaydi — faqat ma'lumot")
        bits = [f"{x['n']}. {x['name']} ({tag})"]
        where = ", ".join(v for v in [x.get("address"), x.get("landmark")] if v)
        bits += [v for v in [where, x.get("distance_text"), f"tel: {x['phone']}" if x.get("phone") else ""] if v]
        lines.append(" — ".join(bits))
    return "\n".join(lines)


def public_options(listing):
    return [{k: x.get(k) for k in PUBLIC_KEYS} | {"services": x.get("specialties") or x.get("services") or []}
            for x in listing]


def _text_only(content):
    texts = [p.text for p in (content.parts or []) if p.text]
    if not texts:
        return None
    return types.Content(role=content.role, parts=[types.Part(text="\n".join(texts))])


def hand_off(router_conv, clinic, exclude_from_id):
    """Yo'naltiruvchi suhbat matnlarini klinika suhbatiga ko'chiradi (tool chaqiruvlarisiz)."""
    conv, _ = Conversation.objects.get_or_create(clinic=clinic, channel=router_conv.channel,
                                                 external_id=router_conv.external_id)
    conv.messages.all().delete()
    conv.pending_slot_id = conv.pending_user_msg_id = None
    conv.patient_name = router_conv.patient_name or conv.patient_name
    conv.patient_phone = router_conv.patient_phone or conv.patient_phone
    conv.save()
    for row in router_conv.messages.filter(id__lt=exclude_from_id).exclude(role="tool").order_by("created_at", "id"):
        c = _text_only(types.Content.model_validate(row.content))
        if c is not None:
            _save(conv, c.role, c)
    return conv


class RouterService:
    def __init__(self, llm_source):
        # llm_source: () -> GeminiLLM (klinika chati bilan bitta klient va zaxira kalitlar)
        self._llm_source = llm_source

    def handle(self, chat_service, channel, user_id, text, location=None, now=None):
        if local_llm.chat_off():
            return {"reply": local_llm.chat_off_reply(), "booking": None}
        conv, _ = Conversation.objects.get_or_create(clinic=None, channel=channel, external_id=str(user_id))
        if location:
            coords = _valid_coords(location.get("lat"), location.get("lng"))
            if coords:
                conv.user_lat, conv.user_lng = coords
                conv.save(update_fields=["user_lat", "user_lng"])
        remember_phone_from_text(conv, text)
        history = _load_history(conv)
        user_content = types.Content(role="user", parts=[types.Part(text=text)])
        user_msg = _save(conv, "user", user_content)
        contents = history + [user_content]
        ctx = {"conversation": conv, "selected": None, "user_text": text}
        prompt = build_prompt(conv, now) + (CYRILLIC_HINT if writes_cyrillic(text) else "")
        llm = self._llm_source()
        # Bemor shu xabarda joy aytgan (kod taniydigan) yoki joylashuv yuborgan bo'lsa — qidiruv majburiy.
        # Jonli sinovda model "qidirib ko'raman" deb tool chaqirmay to'xtab qolardi.
        needs_search = bool(places.lookup(text) or (location and conv.user_lat is not None))
        searched = forced = False

        try:
            for _ in range(MAX_ITERATIONS):
                resp = llm.generate(contents, prompt, tool_declarations=TOOL_DECLARATIONS)
                candidate = resp.candidates[0].content if resp.candidates else None
                calls = resp.function_calls or []
                if not calls and needs_search and not searched and not forced:
                    forced = True
                    log.info("router: model qidiruvsiz javob berdi — find_nearest_clinics majburlanmoqda")
                    resp = llm.generate(contents, prompt, tool_declarations=TOOL_DECLARATIONS,
                                        force_tool="find_nearest_clinics")
                    candidate = resp.candidates[0].content if resp.candidates else None
                    calls = resp.function_calls or []
                searched = searched or any(c.name == "find_nearest_clinics" for c in calls)
                if not calls:
                    reply = (resp.text or "").strip()
                    listing = ctx.get("listing")
                    if listing:
                        # Ro'yxat va yakuniy taklif — kodda: har safar bir xil ko'rinish, eng mosi birinchi
                        intro, closing = intro_from(reply, listing), closing_for(listing)
                        full = f"{intro}\n\n{listing_text(listing)}\n\n{closing}"
                        _save(conv, "model", types.Content(role="model", parts=[types.Part(text=full)]))
                        return {"reply": intro, "options": public_options(listing), "closing": closing,
                                "booking": None}
                    if reply and candidate is not None:
                        _save(conv, "model", candidate)
                    else:
                        reply = reply or FALLBACK_EMPTY
                        _save(conv, "model", types.Content(role="model", parts=[types.Part(text=reply)]))
                    return {"reply": reply, "booking": None}

                model_content = candidate or types.Content(
                    role="model", parts=[types.Part(function_call=c) for c in calls])
                _save(conv, "model", model_content)
                contents.append(model_content)
                parts = []
                for call in calls:
                    result = dispatch(call.name, dict(call.args or {}), ctx)
                    log.info("router tool %s -> %s", call.name, result.get("error", "ok"))
                    parts.append(types.Part.from_function_response(name=call.name, response={"result": result}))
                tool_content = types.Content(role="user", parts=parts)
                _save(conv, "tool", tool_content)
                contents.append(tool_content)

                if ctx["selected"] is not None:
                    # Klinika tanlandi: suhbat klinika registratoriga o'tadi, bemorning shu xabariga u javob beradi
                    clinic = ctx["selected"]
                    hand_off(conv, clinic, exclude_from_id=user_msg.id)
                    result = chat_service.handle(clinic, channel, user_id, text, now=now)
                    from public.api import clinic_dict  # aylanma importdan qochish
                    return {**result, "clinic": clinic_dict(clinic)}
        except LLMError:
            log.exception("Router LLM xatosi")
            conv.messages.filter(id__gte=user_msg.id).delete()
            return {"reply": FALLBACK_TECH, "booking": None}

        log.warning("Router tool-loop chegarasi oshdi")
        _save(conv, "model", types.Content(role="model", parts=[types.Part(text=FALLBACK_TECH)]))
        return {"reply": FALLBACK_TECH, "booking": None}
