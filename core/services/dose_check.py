"""Dozalar suhbatdan olinganini tekshirish: AI yozgan har bir doza raqami shifokor aytgan matnda bo'lishi shart.

Gipoteza mezoni — «dozalarda birorta xato yo'q». Shuning uchun AI dozani o'zidan qo'shsa yoki raqamni
noto'g'ri eshitsa, shifokor buni qizil belgi orqali darhol ko'radi. O'zbekcha son so'zlari («yigirma»,
«besh yuz») ham raqamga aylantiriladi.
"""
import re

APOS = "'ʻ‘’`ʼ"
_UNITS = {
    "bir": 1, "ikki": 2, "uch": 3, "tort": 4, "besh": 5, "olti": 6, "yetti": 7, "sakkiz": 8, "toqqiz": 9,
}
_TENS = {
    "on": 10, "yigirma": 20, "ottiz": 30, "qirq": 40, "ellik": 50, "oltmish": 60, "yetmish": 70,
    "sakson": 80, "toqson": 90,
}
_SCALES = {"yuz": 100, "ming": 1000}
_WORD = re.compile(r"[a-zA-Z" + APOS + r"]+")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _plain(word):
    w = word.lower()
    for a in APOS:
        w = w.replace(a, "")
    # qo'shimchalar: «yigirmata», «beshta», «ikkitadan», «ikkinchi»
    for suf in ("tadan", "ta", "dan", "nchi", "inchi", "ga", "da"):
        if w.endswith(suf) and w[: -len(suf)] in {**_UNITS, **_TENS, **_SCALES}:
            return w[: -len(suf)]
    return w


def words_to_numbers(text):
    """«bir yuz yigirma ga sakson» -> [120, 80]. Oddiy raqamlar ham qaytadi."""
    out = [float(n.replace(",", ".")) for n in NUM_RE.findall(text or "")]
    for segment in re.split(r"[.,;:!?\n()]+", text or ""):
        total, cur, active = 0, 0, False

        def flush():
            if active:
                out.append(float(total + cur))

        for tok in _WORD.findall(segment):
            w = _plain(tok)
            if w in _UNITS:
                if cur % 10:
                    flush(); total, cur = 0, 0
                cur += _UNITS[w]; active = True
            elif w in _TENS:
                if cur % 100:
                    flush(); total, cur = 0, 0
                cur += _TENS[w]; active = True
            elif w == "yuz":
                if cur >= 10:
                    flush(); total, cur = 0, 0
                cur = max(cur, 1) * 100; active = True
            elif w == "ming":
                total += max(cur, 1) * 1000; cur = 0; active = True
            else:
                flush(); total, cur, active = 0, 0, False
        flush()
    if re.search(r"\byarim\b", (text or "").lower()):
        out.append(0.5)
    # «ikki butun besh» -> 2.5, «bir yarim» -> 1.5 (Kotib STT sonni so'z bilan yozadi)
    toks = [_plain(t) for t in re.findall(r"[a-zA-Z" + APOS + r"]+|\d+", text or "")]
    small = {**_UNITS, **_TENS, "nol": 0}
    for i, t in enumerate(toks):
        if i and t in ("butun", "yarim", "yarimdan", "yarimta"):
            whole = small.get(toks[i - 1])
            if whole is None:
                continue
            if 0 < whole < 10 and i > 1 and toks[i - 2] in _TENS:
                whole += _TENS[toks[i - 2]]
            nxt = small.get(toks[i + 1]) if i + 1 < len(toks) else None
            if t != "butun":
                out.append(whole + 0.5)
            elif nxt is not None:
                out.append(float(f"{whole}.{nxt}"))
    return out


def dose_numbers(dose):
    return [float(n.replace(",", ".")) for n in NUM_RE.findall(str(dose or ""))] or words_to_numbers(dose)


def ungrounded_doses(medications, transcript):
    """Suhbatda aytilmagan doza raqamlari bor dorilar: [{"index", "name", "dose", "missing": [..]}]."""
    said = set(words_to_numbers(transcript))
    bad = []
    for i, m in enumerate(medications or []):
        if not isinstance(m, dict) or not m.get("dose"):
            continue
        missing = [n for n in dose_numbers(m["dose"]) if n not in said]
        if missing:
            bad.append({"index": i, "name": m.get("name") or "", "dose": m["dose"],
                        "missing": [int(n) if n.is_integer() else n for n in missing]})
    return bad
