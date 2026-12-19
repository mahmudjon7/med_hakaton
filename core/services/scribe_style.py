"""AI-kotib shifokorning o'ziga moslashadi — lekin TASHXIS QO'YMAYDI.

1) ai_draft: AI'ning asl qoralamasi yozuv bilan birga saqlanadi.
2) Shifokor tuzatib tasdiqlagan yozuvlardan "AI yozgani -> shifokor tuzatgani" juftliklari olinadi va keyingi
   so'rovda AI'ga shu shifokorning YOZISH USLUBI namunasi sifatida beriladi (atamalar, dori yozish shakli,
   yozuv tuzilishi). Tashxis, MKB-10 va bemor ma'lumoti namunalarga KIRMAYDI — AI ularni o'rganmaydi.
3) checks(): kod darajasidagi tekshiruvlar — shifokor ko'zdan kechirishi kerak bo'lgan joylar.
"""
import re

from core.services.drug_check import flag_text, med_flags, unheard_names
from core.services.secure import PASSPORT_RE, pinfl_info
from core.services.stt import own_stt

# Uslub o'rganiladigan maydonlar (tashxis, MKB-10, bemor ma'lumoti — ataylab yo'q)
STYLE_FIELDS = [("complaint", "Shikoyat"), ("history", "Anamnez"), ("examination", "Ko'rik"),
                ("plan", "Davolash va tavsiyalar"), ("tests_ordered", "Tahlillar"), ("next_visit", "Keyingi qabul"),
                ("medications", "Dorilar")]
DRAFT_KEYS = ["patient_full_name", "patient_birth", "patient_gender", "patient_address", "complaint", "history",
              "examination", "diagnosis", "plan", "next_visit", "vitals", "medications", "tests_ordered",
              "allergies", "icd10"]
STYLE_NOTES = 6        # oxirgi nechta tuzatilgan yozuvdan
STYLE_PAIRS = 10       # promptga ko'pi bilan nechta juftlik
PAIR_CHARS = 220


def draft_snapshot(result):
    """AI javobidan saqlanadigan qoralama (transcript — juda katta, saqlanmaydi)."""
    if not isinstance(result, dict):
        return {}
    snap = {}
    for k in DRAFT_KEYS:
        v = result.get(k)
        if isinstance(v, str):
            snap[k] = v[:3000]
        elif isinstance(v, (dict, list)):
            snap[k] = v
    return snap


def _med_text(meds):
    return "; ".join(" ".join(x for x in [m.get("name"), m.get("dose"), m.get("how"), m.get("duration")] if x)
                     for m in (meds or []) if isinstance(m, dict))


def _value(source, key):
    v = source.get(key) if isinstance(source, dict) else getattr(source, key, "")
    if key == "medications":
        return _med_text(v)
    return re.sub(r"\s+", " ", str(v or "")).strip()


def corrections(note):
    """Shifokor tuzatgan maydonlar (AI qoralamasi bilan solishtirib). Qoralama saqlanmagan bo'lsa — []."""
    draft = note.ai_draft or {}
    if not draft:
        return []
    changed = []
    for key in DRAFT_KEYS:
        if key == "vitals":
            a = {k: str(v).strip() for k, v in (draft.get("vitals") or {}).items() if str(v).strip()}
            b = {k: str(v).strip() for k, v in (note.vitals or {}).items() if str(v).strip()}
            if a != b:
                changed.append(key)
        elif _value(draft, key) != _value(note, key):
            changed.append(key)
    return changed


def style_examples(doctor):
    """Shu shifokor tuzatib tasdiqlagan yozuvlardan uslub namunalari (matn) yoki ""."""
    from core.models import VisitNote

    pairs = []
    notes = (VisitNote.objects.filter(doctor=doctor, status=VisitNote.FINAL).exclude(ai_draft={})
             .order_by("-finalized_at")[:STYLE_NOTES * 3])
    used = 0
    for n in notes:
        draft, got = n.ai_draft or {}, False
        for key, label in STYLE_FIELDS:
            a, b = _value(draft, key), _value(n, key)
            if b and a != b:
                pairs.append(f"- {label}: AI yozgan «{a[:PAIR_CHARS] or '—'}» -> shifokor yozgan «{b[:PAIR_CHARS]}»")
                got = True
        used += got
        if used >= STYLE_NOTES or len(pairs) >= STYLE_PAIRS:
            break
    text = "\n".join(pairs[:STYLE_PAIRS])
    dx = diagnosis_forms(doctor)
    if dx:
        text += ("\nShifokorning tashxis yozish shakli va MKB-10 kodlari (FAQAT shu suhbatda shifokor shu tashxisni "
                 "aytgan bo'lsa, uni shu shaklda yoz; aks holda tashxis maydoni bo'sh qoladi):\n" + dx)
    return text.strip()


def diagnosis_forms(doctor, limit=12):
    """Shifokor tasdiqlagan tashxislarining yozilish shakli va MKB-10 kodi (AI tashxis qo'yishi uchun EMAS)."""
    from core.models import VisitNote

    seen, out = set(), []
    for dx, icd in (VisitNote.objects.filter(doctor=doctor, status=VisitNote.FINAL).exclude(diagnosis="")
                    .order_by("-finalized_at").values_list("diagnosis", "icd10")[:100]):
        key = (dx.strip().lower(), icd)
        if key in seen:
            continue
        seen.add(key)
        out.append(f"- «{dx.strip()[:120]}»" + (f" — {icd}" if icd else ""))
        if len(out) >= limit:
            break
    return "\n".join(out)


STYLE_RULES = (
    "\n\nSHU SHIFOKORNING YOZISH USLUBI — uning oldingi yozuvlarida AI yozgani va shifokor tuzatgani. "
    "Bulardan FAQAT yozish uslubini o'rgan: atamalar, qisqartmalar, dori va tavsiyalarni yozish shakli, tuzilish. "
    "Mazmunni ko'chirma: har yozuvga faqat SHU suhbatda aytilganini yoz. Tashxis qoidasi o'zgarmaydi — "
    "SEN HECH QACHON TASHXIS QO'YMAYSAN: tashxisni faqat shu suhbatda shifokor aytgan bo'lsa yoz (shifokorning "
    "odatdagi yozish shaklida va kodida); shifokor aytmagan bo'lsa tashxis va MKB-10 bo'sh qoladi, belgilar "
    "o'xshasa ham namunalardagi tashxislarni hech qachon qo'shma.\n"
)

# --- kod darajasidagi tekshiruvlar (shifokor ko'zdan kechirsin) ---

_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _nums(text):
    return [float(x.replace(",", ".")) for x in _NUM.findall(str(text or ""))]


def checks(data):
    """Shubhali joylar ro'yxati (o'zbekcha qisqa matnlar). data — AI natijasi (dict) yoki VisitNote."""
    get = (lambda k: data.get(k)) if isinstance(data, dict) else (lambda k: getattr(data, k, None))
    out = list(get("local_notes") or [])
    v = get("vitals") or {}
    bp = _nums(v.get("bp"))
    if v.get("bp") and (len(bp) < 2 or not (60 <= bp[0] <= 260 and 30 <= bp[1] <= 160) or bp[0] <= bp[1]):
        out.append(f"Qon bosimi «{v.get('bp')}» — odatiy chegaradan tashqarida, tekshiring")
    for key, label, lo, hi in (("pulse", "Puls", 30, 220), ("temp", "Harorat", 34, 43),
                               ("spo2", "SpO₂", 50, 100), ("resp", "Nafas soni", 6, 60)):
        n = _nums(v.get(key))
        if v.get(key) and (not n or not lo <= n[0] <= hi):
            out.append(f"{label} «{v.get(key)}» — odatiy chegaradan tashqarida, tekshiring")
    flags = med_flags(get("medications"))
    out += [flag_text(f) for f in flags]
    if own_stt():  # Kotib matni AI'ga bog'liq emas: AI nomni o'zi tuzatgan bo'lsa, shifokor bilishi kerak
        asked = {f["name"] for f in flags}
        out += [f"Dori nomi «{n}» — ovozda aynan shunday eshitilmadi, tekshiring"
                for n in unheard_names(get("medications"), get("transcript")) if n not in asked]
    for m in get("medications") or []:
        if isinstance(m, dict) and m.get("name") and not m.get("dose"):
            out.append(f"«{m['name']}» — dozasi aytilmagan")
    if get("diagnosis") and not get("icd10"):
        out.append("MKB-10 kodi aniqlanmadi — tashxisga kodni o'zingiz qo'ying")
    fields = [get(k) for k in ("complaint", "history", "examination", "diagnosis", "plan", "tests_ordered")]
    fields += [_med_text(get("medications"))]
    if any("[?]" in str(f or "") for f in fields):
        out.append("[?] bilan belgilangan joy — aniq eshitilmagan, tekshiring")
    out += identity_checks(get("patient_passport"), get("patient_pinfl"), get("patient_birth"), get("patient_gender"))
    return out[:10]


def identity_checks(passport, pinfl, birth, gender):
    """Pasport/JSHSHIR formati va JSHSHIR ichidagi tug'ilgan sana/jins suhbatdagisiga mosligi (faqat ogohlantirish)."""
    out = []
    if passport and not PASSPORT_RE.match(passport):
        out.append(f"Pasport «{passport}» — 2 harf + 7 raqam bo'lishi kerak, tekshiring")
    if pinfl:
        info = pinfl_info(pinfl)
        if info is None:
            out.append(f"JSHSHIR «{pinfl}» — 14 raqam (to'g'ri tuzilishda) bo'lishi kerak, tekshiring")
        else:
            born, sex = info
            m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", str(birth or ""))
            if m and (int(m[1]), int(m[2]), int(m[3])) != (born.day, born.month, born.year):
                out.append(f"JSHSHIR bo'yicha tug'ilgan sana {born:%d.%m.%Y} — aytilgan sanaga mos emas, tekshiring")
            if gender in ("erkak", "ayol") and gender != sex:
                out.append(f"JSHSHIR bo'yicha jinsi «{sex}» — aytilganiga mos emas, tekshiring")
    return out
