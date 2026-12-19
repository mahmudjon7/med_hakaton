"""So'z bilan yozilgan sonlarni raqamga o'girish va o'lchovlarni qoida bilan ajratish (modelsiz, xatosiz takrorlanadi).

«bosim bir yuz yigirma ga sakson» -> «bosim 120 ga 80»; «o'ttiz sakkiz butun besh» -> «38.5».
"""
import re

_D = {"nol": 0, "bir": 1, "ikki": 2, "uch": 3, "tort": 4, "besh": 5, "olti": 6, "yetti": 7, "sakkiz": 8, "toqqiz": 9}
_T = {"on": 10, "yigirma": 20, "ottiz": 30, "qirq": 40, "ellik": 50, "oltmish": 60, "yetmish": 70, "sakson": 80,
      "toqson": 90}
_NUM = {**_D, **_T, "yuz": 100, "ming": 1000}
_SUF = re.compile(r"(tadan|tagacha|gacha|dan|ta|da|ga)$")
_TOK = re.compile(r"[^\W\d_]+(?:['ʻʼ‘’`][^\W\d_]+)*|\d+(?:[.,]\d+)?|\s+|.", re.S)
# Yolg'iz «bir» — ko'pincha artikl («bir oz», «yana bir»): faqat shu so'zlar oldida son
_UNIT = re.compile(r"(marta|mahal|kun|hafta|oy|yil|soat|daqiqa|tabletka|kapsula|qoshiq|tomchi|ampula|mg|milli|gramm|litr|"
                   r"yosh|dona|butun|yarim|mml|ml|foiz)")


def _split(w):
    p = re.sub("['ʻʼ‘’`]", "", w.lower())
    if p in _NUM:
        return p, ""
    m = _SUF.search(p)
    return (p[:m.start()], m[1]) if m and p[:m.start()] in _NUM else (None, "")


def digits_text(text):
    tk = _TOK.findall(text or "")
    out, i = [], 0
    while i < len(tk):
        p, suf = _split(tk[i])
        if p is None:
            out.append(tk[i])
            i += 1
            continue
        total = cur = 0
        low, j, used, last = 10 ** 6, i, 0, ""
        while j < len(tk):
            q, s = _split(tk[j])
            if q is None:
                break
            v = _NUM[q]
            if q == "ming":
                if used and low == 10 ** 6:
                    break
                total, cur, low = (cur or 1) * 1000, 0, 1000
            elif q == "yuz":
                if used and not (0 < cur < 10) and low != 1000:
                    break
                cur, low = (cur or 1) * 100, 100
            elif v >= 10:
                if used and low <= 10:
                    break
                cur, low = cur + v, 10
            else:
                # «yigirma bir yuz»: «bir» keyingi yuzlikka tegishli
                nxt = _split(tk[j + 2])[0] if j + 2 < len(tk) and tk[j + 1].isspace() else None
                if used and (low <= 1 or v == 0 or (nxt == "yuz" and low <= 100)):
                    break
                cur, low = cur + v, 1
            used, last = used + 1, s
            j += 1
            if s or not (j + 1 < len(tk) and tk[j].isspace() and _split(tk[j + 1])[0]):
                break
            j += 1
        while j > i and tk[j - 1].isspace():
            j -= 1
        value = total + cur
        rest = [t for t in tk[j:j + 4] if not t.isspace()]
        nxt = rest[0].lower() if rest else ""
        after_ga = re.search(r"\d\s+(ga|ustiga)\s+$", "".join(out[-4:]))  # «160 ga yuz» — bosimning ikkinchi soni
        if used == 1 and p in ("bir", "yuz") and not last and not _UNIT.match(nxt) and not after_ga:
            out += tk[i:j]  # «bir oz», «yuzi» — son emas
            i = j
            continue
        num = str(value)
        if not last and nxt == "butun" and len(rest) > 1 and _split(rest[1])[0] in _NUM:
            q, last = _split(rest[1])
            num += f".{_NUM[q]}"
            j += tk[j:].index(rest[1]) + 1
        elif not last and re.fullmatch(r"yarim(dan|ga|ta)?", nxt):
            num, last = num + ".5", nxt[5:]
            j += tk[j:].index(rest[0]) + 1
        out.append(num + (" " + last if last else ""))
        i = j
    return "".join(out)


_N = r"(\d{1,3}(?:[.,]\d{1,2})?)(?![\d]|[.,]\d)"
_VITAL = {  # kalit: (naqsh, eng kichik, eng katta, birlik)
    "pulse": (rf"\b(?:puls?|yurak urishi)\b\D{{0,20}}?{_N}", 30, 220, " /daq"),
    "temp": (rf"\b(?:harorat|temperatura)(?:i|si)?\b\D{{0,20}}?{_N}(?!\s*(?:dan|ga)?\s*(?:osh|ko'tar|yuqori))", 34, 43, " °C"),
    "spo2": (rf"\b(?:saturatsiya|kislorod)(?:i|si)?\b\D{{0,20}}?{_N}", 50, 100, "%"),
    "resp": (rf"\bnafas (?:soni|olish(?:i)?)\b\D{{0,20}}?{_N}", 6, 60, " /daq"),
    "weight": (rf"\b(?:vazn|vazni|og'irligi)\b\D{{0,15}}?{_N}", 2, 300, " kg"),
    "height": (rf"\bbo'yi?\b\D{{0,15}}?{_N}", 40, 230, " sm"),
}
_BP = re.compile(r"\b(?:qon )?bosim(?:i|ingiz)?\b\D{0,25}?(\d{2,3})\s*(?:ga|/|ustiga|-|,)?\s*(\d{2,3})\b")


def find_vitals(digit_text):
    """Shifokor aytgan o'lchovlar. «bosimim», «isitmam» (bemorning o'z gapi) va «38 dan oshsa» (shart) olinmaydi."""
    t = re.sub("[ʻʼ‘’`]", "'", digit_text or "").lower()
    out = dict.fromkeys(("bp", "pulse", "temp", "spo2", "resp", "weight", "height"), "")
    for m in _BP.finditer(t):
        a, b = int(m[1]), int(m[2])
        if 60 <= a <= 260 and 30 <= b <= 160 and a > b:
            out["bp"] = f"{a}/{b} mm sim.ust."
            break
    for key, (pat, lo, hi, unit) in _VITAL.items():
        for m in re.finditer(pat, t):
            v = m[1].replace(",", ".")
            if lo <= float(v) <= hi:
                out[key] = v + unit
                break
    return out
