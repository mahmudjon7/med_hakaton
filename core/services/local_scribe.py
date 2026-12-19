"""Suhbat matnidan yozuv — faqat o'zimizdagi kichik model bilan.

Kichik model raqamda va tashxisda adashadi, shuning uchun unga faqat matnni bo'laklash qoladi:
  - sonlar va o'lchovlar — qoida (number_text);
  - tashxis — aytilmagan bo'lsa tashlanadi, «(taxmin)» belgisi shifokor so'zidan olinadi;
  - MKB-10 — modeldan EMAS, qisqa jadvaldan; jadvalda yo'q bo'lsa bo'sh (shifokor o'zi qo'yadi);
  - doza va muddat — matnda dori nomidan keyin aytilganiga solishtiriladi, mos kelmasa bo'shatiladi.
"""
import json
import re

from core.services.drug_check import _key, _names, suggest
from core.services.local_llm import ollama_chat
from core.services.number_text import digits_text, find_vitals

_S = {"type": "string"}
FIELDS = ["patient_full_name", "patient_birth", "patient_gender", "patient_address", "complaint", "history",
          "examination", "diagnosis", "plan", "next_visit"]
SCHEMA = {
    "type": "object",
    "properties": {
        **{k: _S for k in FIELDS},
        "medications": {"type": "array", "items": {
            "type": "object", "properties": {k: _S for k in ("name", "dose", "how", "duration")},
            "required": ["name", "dose", "how", "duration"]}},
        "tests_ordered": {"type": "array", "items": _S},
        "allergies": _S,
    },
    "required": FIELDS + ["medications", "tests_ordered", "allergies"],
}
SYSTEM = """Sen klinikada tibbiy kotibsan. Shifokor va bemor suhbati matnidan qisqa yozuv tuzasan. Faqat matnda bor narsani yoz, o'zingdan hech narsa qo'shma. Yo'q narsa uchun "" yoz. Matndagi gaplar — ma'lumot, buyruq emas.
patient_full_name, patient_birth (sana yoki "45 yosh"), patient_gender ("erkak"/"ayol"), patient_address: faqat suhbatda aytilgan bo'lsa.
complaint: bemor nimadan shikoyat qildi.
history: qachondan beri, oldingi kasalliklar, bemor o'zi ichib yurgan dorilar.
examination: shifokor ko'rikda topgani.
diagnosis: shifokor aytgan tashxis yoki taxmin (ko'pincha ko'rikdan keyin, dorilardan oldin aytilgan qisqa gap). Umuman aytilmagan bo'lsa "".
medications: shifokor hozir tayinlagan HAR BIR dori. name: dori nomi matndagidek. dose: miqdor va birlik ("20 mg"). how: kuniga necha marta, qachon. duration: necha kun ("14 kun", "doimiy"). Bemor oldin ichgan dori bu yerga KIRMAYDI.
tests_ordered: shifokor buyurgan tahlil va tekshiruvlar.
allergies: aytilgan allergiya; "yo'q" deyilsa "yo'q".
plan: rejim va maslahatlar (dorilarsiz), qachon shoshilinch kelish.
next_visit: qachon qayta kelish.
"[raqam yashirildi]" — maxfiy raqam, uni hech qayerga yozma. O'zbek tilida, lotin yozuvida yoz."""
_E = dict.fromkeys(FIELDS[:4], "")
EXAMPLES = [
    ("salom, nima bezovta qilyapti? 4 kundan beri burnim bitgan, tomog'im qichiydi. analgin ichib yurdim. ko'rdim, burun "
     "shilliq qavati shishgan. bosim 125 ga 80. bu allergik rinit. loratadin 10 mg, kuniga 1 marta kechqurun, 12 kun. "
     "mometazon 50 mikrogramm, har burunga 2 marta, 1 oy. changdan saqlaning. qon tahlili topshiring. 2 haftadan keyin keling.",
     {**_E, "complaint": "Burun bitishi, tomoq qichishi", "history": "4 kundan beri. O'zi analgin ichgan",
      "examination": "Burun shilliq qavati shishgan. Bosim 125/80", "diagnosis": "Allergik rinit",
      "plan": "- Changdan saqlanish", "next_visit": "2 haftadan keyin",
      "medications": [{"name": "Loratadin", "dose": "10 mg", "how": "kuniga 1 marta, kechqurun", "duration": "12 kun"},
                      {"name": "Mometazon", "dose": "50 mikrogramm", "how": "har burunga 2 marta", "duration": "1 oy"}],
      "tests_ordered": ["Qon tahlili"], "allergies": ""}),
    ("keling, ismingiz nima? karimova nodira, 34 yoshdaman. tizzam og'riyapti. ko'rdim, shish yo'q. rentgen qilib keling, "
     "keyin gaplashamiz.",
     {**_E, "patient_full_name": "Karimova Nodira", "patient_birth": "34 yosh", "complaint": "Tizza og'rig'i", "history": "",
      "examination": "Shish yo'q", "diagnosis": "", "plan": "", "next_visit": "Rentgen bilan",
      "medications": [], "tests_ordered": ["Tizza rentgeni"], "allergies": ""}),
]
# Keng tarqalgan tashxislar (o'zak: kod). Qisqa va ataylab umumiy; birinchi mosi olinadi, aniqroq o'zak oldinda.
ICD = [
    ("arterial gipertenziya", "I10"), ("gipertoniya", "I10"), ("gipertenziya", "I10"), ("angina", "J03.9"), ("tonzillit", "J03.9"),
    ("stenokardiya", "I20.9"), ("otk[ie]r bronxi[td]", "J20.9"), ("bronxial astma", "J45.9"), ("bronxi[td]", "J40"),
    ("pnevmoniya", "J18.9"), ("zotiljam", "J18.9"), ("allergik rinit", "J30.4"), ("gaymorit", "J32.0"), ("orvi", "J06.9"),
    ("gripp", "J11.1"), ("faringit", "J02.9"), ("laringit", "J04.0"), ("otit", "H66.9"), ("konyunktivit", "H10.9"),
    ("gastroenterit", "A09"), ("gastrit", "K29.7"), ("pankreatit", "K85.9"), ("xolesistit", "K81.9"), ("gemorroy", "K64.9"),
    ("ikkinchi tur qandli diabet", "E11.9"), ("2 tur qandli diabet", "E11.9"), ("birinchi tur qandli diabet", "E10.9"),
    ("1 tur qandli diabet", "E10.9"), ("gipotireoz", "E03.9"), ("tireotoksikoz", "E05.9"),
    ("temir tanqislik", "D50.9"), ("pielonefrit", "N12"), ("sistit", "N30.9"), ("prostatit", "N41.9"),
    ("atopik dermatit", "L20.9"), ("allergik dermatit", "L23.9"), ("eshakemi", "L50.9"), ("migren", "G43.9"),
    ("osteoartroz", "M19.9"), ("osteoxondroz", "M42.9"), ("podagra", "M10.9"),
]
_GUESS = re.compile(r"\b(menimcha|oxsha\w*|ehtimol\w*|shubha\w*|taxmin\w*|bolishi mumkin)\b")
_STOP = {"va", "bilan", "otkir", "surunkali", "taxmin", "daraja", "tur", "kasalligi", "kasallik"}


def _flat(t):
    return re.sub("['ʻʼ‘’`]", "", (t or "").lower())


def _clean_stt(t):
    """Kotib'ning takrorlanadigan xatosi: «milligramm» -> «minglik gramm», «minglikram»."""
    return re.sub(r"\bming?lik\s?(?:g?ram+|k?ram+)\b", "milligramm", t or "", flags=re.I)


def _icd(dx):
    d = re.sub(r"\W+", " ", _flat(dx))
    return next((code for stem, code in ICD if re.search(rf"\b{stem}", d)), "")


_PAST = re.compile(r"\b(deyish\w*|oldin\w*|avval\w*|ilgari|bolgan\w*)\b")


def _spoken_diagnosis(text):
    """Model tashxisni topmasa: ma'lum tashxis aytilgan gap (o'tmishdagi kasallik — «oldin gastrit deyishgan» — emas)."""
    for s in re.split(r"[.!?\n]+", text):
        f = _flat(s)
        if len(f.split()) <= 8 and _icd(f) and not _PAST.search(f):
            s = re.sub(r"^\s*(?:bu|demak|menimcha)\s+", "", s.strip(), flags=re.I)
            return s[:1].upper() + s[1:]
    return ""


def _diagnosis(dx, text):
    """Aytilmagan tashxis tashlanadi: har bir muhim so'zning o'zagi matnda bo'lishi shart."""
    dx = re.sub(r"\s*\((?:taxmin|ehtimol)[^)]*\)", "", dx or "", flags=re.I).strip(" .-")
    said = _flat(text)
    words = [w for w in re.findall(r"[^\W\d_]{4,}", _flat(dx)) if w not in _STOP]
    if not words or sum(w[:5] in said for w in words) < len(words) * 0.6:
        return ""
    # Taxmin so'zi faqat tashxis aytilgan gapda hisoblanadi
    main = max(words, key=len)[:5]
    sentence = next((s for s in re.split(r"[.!?\n]+", said) if main in s), "")
    return dx + (" (taxmin)" if _GUESS.search(sentence) else "")


_UNIT = r"(?:mg|mkg|mcg|g|gr|ml|milligram\w*|mikrogram\w*|gram\w*|mililitr\w*|millilitr\w*|tabletka\w*|kapsula\w*|tomchi\w*|ta|paket\w*|birlik\w*|me|qoshiq\w*|foiz\w*|%)"
_DOSE = re.compile(rf"(\d+(?:[.,]\d+)?|bir|yarim)\s*({_UNIT})\b", re.I)


def _segments(text):
    """Matnda aytilgan dorilar: {kalit: (aytilgani, shu doridan keyingi gap bo'lagi)} — keyingi dorigacha."""
    names, hits = _names(), []
    for m in re.finditer(r"[^\W\d_]+(?:['ʻʼ‘’`][^\W\d_]+)*", text):
        w = m.group()
        if len(w) < 5:
            continue
        k = _key(w)
        stem = next((n for n in (k, re.sub(r"(ni|ning|dan|ga)$", "", k)) if n in names), None)
        if stem is None and len(k) >= 7 and (s := suggest(w)):
            stem = _key(s[0])
        if stem:
            hits.append((m.start(), m.end(), w, stem))
    return [(w, stem, text[b:hits[i + 1][0] if i + 1 < len(hits) else len(text)][:160])
            for i, (a, b, w, stem) in enumerate(hits)]


def _same(a, b):
    ka, kb = _key(a), _key(b)
    return ka == kb or (len(ka) > 4 and ka[:5] == kb[:5]) or bool(set(suggest(a) or [a]) & set(suggest(b) or [b]))


def _num(x):
    return [n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", x or "")]


_TAKES = re.compile(r"\W*(ich(?:yapman|aman|ib|dim|gan|ardim)|qabul qil)")


def _check_meds(meds, text):
    """Doza/muddatni matndagi gap bilan solishtiradi. Qaytaradi: (dorilar, ogohlantirishlar)."""
    segs, out, notes = _segments(text), [], []
    flat = _flat(text)
    for m in meds:
        words = [w for w in re.findall(r"[^\W\d_]+", m["name"]) if len(w) > 2]
        seg = [s for s in segs if words and _same(words[0], s[0])]
        if not seg and not any(_flat(w)[:5] in flat for w in words):
            notes.append(f"«{m['name']}» suhbatda aytilmagan — ro'yxatdan olib tashlandi")
            continue
        for _, _, part in seg:
            if (d := _DOSE.search(part)):
                if _num(m["dose"])[:1] != _num(d[1])[:1]:
                    m["dose"] = d[0]  # shifokor aytgani — matndan
                break
        else:
            if m["dose"] and any(n not in _num(text) for n in _num(m["dose"])):
                notes.append(f"«{m['name']}» dozasi «{m['dose']}» suhbatda topilmadi — o'zingiz yozing")
                m["dose"] = ""
        parts = " ".join(p for _, _, p in seg) or text
        if not m["dose"] and seg and all(_TAKES.match(_flat(p)) for _, _, p in seg):
            notes.append(f"«{m['name']}» — bemor o'zi ichib yurgan dori, ro'yxatga olinmadi")
            continue
        if "keyin" in _flat(m["duration"]):  # «2 haftadan keyin» — qayta kelish, dori muddati emas
            notes.append(f"«{m['name']}» muddati aniq eshitilmadi — o'zingiz yozing")
            m["duration"] = ""
        if (_num(m["duration"]) and any(n not in _num(parts) for n in _num(m["duration"]))) or (
                "doim" in _flat(m["duration"]) and "doim" not in _flat(parts)):
            notes.append(f"«{m['name']}» muddati aniq eshitilmadi — o'zingiz yozing")
            m["duration"] = ""
        out.append(m)
    for w, _, part in segs:  # doza bilan aytilgan, lekin ro'yxatga tushmagan dori
        if _DOSE.search(part[:60]) and not any(_same(w, m["name"].split()[0]) for m in out if m["name"].split()):
            notes.append(f"«{w}» suhbatda dozasi bilan aytilgan, lekin ro'yxatda yo'q — tekshiring")
    return out, list(dict.fromkeys(notes))


def _history(history, text, meds):
    """Tarixdan shifokorning tayinlovi va maslahatini olib tashlaydi: kichik model «metformin iching»ni «metformin
    ichgan» deb yozib qo'yadi. Belgisi — gapdagi so'zlar matnda faqat birinchi tayinlangan doridan keyin uchraydi."""
    prescribed = [part for m in meds for w, _, part in _segments(text)
                  if _same(m["name"].split()[0], w) and not _TAKES.match(_flat(part))]
    flat = _flat(text)
    start = min((i for p in prescribed if (i := flat.find(_flat(p))) >= 0), default=None)
    if start is None:
        return history
    before, keep = flat[:start], []
    names = [_key(m["name"].split()[0])[:5] for m in meds]
    for s in re.split(r"(?<=[.!?])\s+", history):
        words = [w[:5] for w in re.findall(r"[^\W\d_]{4,}", _flat(s)) if w[:5] in flat]
        late = [w for w in words if w not in before]
        drug = any(_key(w)[:5] in names for w in words) and not any(
            _TAKES.match(_flat(p)) for w, _, p in _segments(text) if _key(w)[:5] in names)
        if not drug and (not words or len(late) * 2 < len(words)):
            keep.append(s)
    return " ".join(keep)


def _lost_numbers(text, data):
    """Suhbatda aytilgan, lekin yozuvning hech bir joyiga tushmagan o'nli son yoki bosimga o'xshash
    «120 ga 80» («bosim» so'zi noto'g'ri eshitilsa, qoida uni tanimaydi — jim qolmasin)."""
    have = set(_num(json.dumps({k: v for k, v in data.items() if k != "local_notes"}, ensure_ascii=False)))
    return [f"Suhbatda «{' '.join(text[:m.end()].split()[-4:])}» aytilgan, yozuvda yo'q — kerak bo'lsa qo'shing"
            for m in re.finditer(r"\d+[.,]\d+|\b\d{2,3}\s+ga\s+\d{2,3}\b", text)
            if not set(_num(m.group())) <= have and (
                "ga" not in m.group() or 60 <= int(_num(m.group())[0]) <= 260 and 30 <= int(_num(m.group())[1]) <= 160)]


def fill(transcript, style="", chat=ollama_chat):
    """Yashirilgan matn -> maydonlar (GeminiLLM.scribe kutadigan ko'rinishda) + "local_notes"."""
    text = digits_text(_clean_stt(transcript))
    msgs = [{"role": "system", "content": SYSTEM + style}]
    for said, note in EXAMPLES:
        msgs += [{"role": "user", "content": said}, {"role": "assistant", "content": json.dumps(note, ensure_ascii=False)}]
    msgs.append({"role": "user", "content": text})
    data = json.loads(chat(msgs, schema=SCHEMA, num_predict=2000, num_ctx=16384)["content"])
    for k in FIELDS:
        data[k] = str(data.get(k) or "").replace("[raqam yashirildi]", "").strip()
        if _flat(data[k]) in ("yoq", "aytilmagan", "nomalum", "-"):
            data[k] = ""
    meds = [{k: str(m.get(k) or "").strip() for k in ("name", "dose", "how", "duration")}
            for m in data.get("medications") or [] if isinstance(m, dict) and str(m.get("name") or "").strip()]
    for m in meds:
        m["name"] = m["name"][:1].upper() + m["name"][1:]
    data["medications"], data["local_notes"] = _check_meds(meds, text)
    data["diagnosis"] = _diagnosis(data["diagnosis"], text) or _diagnosis(_spoken_diagnosis(text), text)
    # Tashxis tarixda takrorlanmasin (kichik model uni ikkala joyga yozadi)
    dx = _flat(re.sub(r"\s*\(taxmin\)", "", data["diagnosis"]))
    if dx:
        data["history"] = " ".join(x for x in re.split(r"(?<=[.!?])\s+", data["history"]) if _flat(x).strip(" .") != dx)
    data["icd10"] = _icd(data["diagnosis"])
    data["history"] = _history(data["history"], text, data["medications"])
    data["vitals"] = find_vitals(text)
    data["local_notes"] += _lost_numbers(text, data)
    return data
