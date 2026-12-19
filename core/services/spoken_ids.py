"""So'z bilan aytilgan pasport, JSHSHIR va telefon raqamlari: «pasportim a be bir ikki uch to'rt besh olti yetti».

Kotib STT sonlarni so'z bilan yozadi. find() ularni topadi: yashirish (mask) va shu yerda, Gemini'siz ajratib olish
(extract) uchun. Dozalar va o'lchovlar yashirilmasligi kerak: kalit so'zsiz faqat uzun ketma-ketlik olinadi.
"""
import re

MARK = "[raqam yashirildi]"
_D = {"nol": 0, "bir": 1, "ikki": 2, "uch": 3, "tort": 4, "besh": 5, "olti": 6, "yetti": 7, "sakkiz": 8, "toqqiz": 9}
_T = {"on": 10, "yigirma": 20, "ottiz": 30, "qirq": 40, "ellik": 50, "oltmish": 60, "yetmish": 70, "sakson": 80,
      "toqson": 90}
_APOS = "'ʻʼ‘’`"
_WORD = re.compile(rf"[^\W\d_]+(?:[{_APOS}][^\W\d_]+)*|\d+")
_GAP = re.compile(r"[\s,\-:]*")
_KEY = re.compile(r"(pasport|seriya|jshshir|pinfl|telefon)")


def _plain(w):
    return re.sub(f"[{_APOS}]", "", w.lower())


def _is_num(w):
    return w.isdigit() or w in _D or w in _T or w in ("yuz", "ming")


def _digits(words):
    """[«to'qson», «bir», «yuz», «yigirma», «uch»] -> «90123»: har tugagan son ketma-ket yoziladi."""
    out, cur, low = "", None, 1000  # low — joriy songa qo'shsa bo'ladigan xona chegarasi

    def push():
        return out + (str(cur) if cur is not None else "")

    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if w.isdigit():
            out, cur, low = push() + w, None, 1000
        elif w in _D:
            v = _D[w]
            if cur is not None and v and low == 10 and nxt not in ("yuz", "ming"):
                cur, low = cur + v, 1
            else:
                out, cur, low = push(), v, 1
        elif w in _T:
            if cur is not None and low == 100:
                cur, low = cur + _T[w], 10
            else:
                out, cur, low = push(), _T[w], 10
        elif w == "yuz":
            if cur is not None and low == 1 and 0 < cur < 10:
                cur, low = cur * 100, 100
            else:
                out, cur, low = push(), 100, 100
            if nxt in _D:  # «bir yuz besh» = 105
                low = 10
        else:  # ming
            cur, low = (cur or 1) * 1000, 1000
    return push()


def find(text):
    """[(boshi, oxiri, turi, harflar, raqamlar)]; turi: passport | pinfl | phone | ''."""
    s = text or ""
    tk = [(_plain(m.group()), m.start(), m.end()) for m in _WORD.finditer(s)]
    out, i, key = [], 0, ""
    while i < len(tk):
        w = tk[i][0]
        k = _KEY.match(w)
        if k:
            key = {"telefon": "phone", "jshshir": "pinfl", "pinfl": "pinfl"}.get(k[1], "passport")
            i += 1
            continue
        if key and w.startswith("raqam"):
            i += 1
            continue

        def ok(q):
            return _is_num(q) or (key == "passport" and len(q) <= 2 and q.isalpha())
        if ok(w):
            j = i
            while j + 1 < len(tk) and ok(tk[j + 1][0]) and _GAP.fullmatch(s[tk[j][2]:tk[j + 1][1]]):
                j += 1
            run = [t[0] for t in tk[i:j + 1]]
            nums = [q for q in run if _is_num(q)]
            digits = _digits(nums)
            singles = sum(q in _D or len(q) == 1 for q in nums)
            if nums and (key or len(digits) >= 9 or singles >= 6):
                kind = key or ("pinfl" if len(digits) == 14 else "")
                out.append((tk[i][1], tk[j][2], kind, "".join(q for q in run if not _is_num(q)), digits))
            i = j + 1
        else:
            i += 1
        key = ""
    return out


def mask_spoken(text):
    for a, b, *_ in reversed(find(text)):
        text = text[:a] + MARK + text[b:]
    return text or ""


def extract(text):
    """Pasport va JSHSHIR qiymati. Harfi to'liq eshitilmagan pasport «??1234567» — tekshiruv shifokorga ko'rsatadi."""
    out = {"patient_passport": "", "patient_pinfl": ""}
    for _, _, kind, letters, digits in find(text):
        if len(digits) == 14:
            out["patient_pinfl"] = digits
        elif kind == "passport" and len(digits) == 7:  # chala raqam (shovqin) yozilmaydi, shifokor o'zi kiritadi
            out["patient_passport"] = (letters.upper() if len(letters) == 2 else "??") + digits
        elif kind == "pinfl":
            out["patient_pinfl"] = digits
    return out
