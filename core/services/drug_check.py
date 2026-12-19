"""Dori nomi imlosi: ro'yxatdagi nomga juda o'xshash, lekin boshqacha yozilgan bo'lsa — shifokordan SO'RAYDI.

Nom hech qachon o'zi almashtirilmaydi: o'xshash nomli dorilar ko'p, noto'g'ri almashtirish xavfli.
Ro'yxatda o'xshashi yo'q nom (yangi brend) haqida hech narsa aytilmaydi.
"""
import re
from functools import lru_cache
from pathlib import Path

LIST = Path(__file__).resolve().parent.parent / "data" / "dorilar.txt"
_CYR = dict(zip("абвгдежзийклмнопрстуфхцчшъыьэқғҳўёюя",
                ["a", "b", "v", "g", "d", "e", "j", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f",
                 "x", "s", "ch", "sh", "", "i", "", "e", "q", "g", "h", "o", "yo", "yu", "ya"]))


def _key(name):
    """Yozilishi har xil, o'qilishi bir xil nomlar bitta kalitga tushadi (Amoxicillin = Amoksitsillin)."""
    s = "".join(_CYR.get(c, c) for c in (name or "").lower())
    s = re.sub(r"[^a-z]", "", s)
    s = s.replace("ts", "s").replace("ks", "x").replace("ph", "f")
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = re.sub(r"c(?!h)", "k", s)
    return re.sub(r"(.)\1", r"\1", s)


@lru_cache(maxsize=1)
def _names():
    out = {}
    for line in LIST.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            for n in filter(None, (x.strip() for x in line.split(","))):
                out.setdefault(_key(n), n)
    return out


def _cost(x, y):
    """Unlilar nutqda ko'p adashadi (Amiprazol / Omeprazol) — yengil xato."""
    return 0 if x == y else 0.5 if x in "aeiou" and y in "aeiou" else 1


def _dist(a, b, limit):
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + _cost(x, y)))
        row = new
    return row[-1]


def suggest(name):
    """O'xshash nomlar (ko'pi bilan 2 ta). Nom to'g'ri yoki o'xshashi yo'q bo'lsa — []."""
    names = _names()
    words = [k for k in (_key(w) for w in re.split(r"[\s(),/+]+", name or "")) if len(k) >= 3]
    whole = _key(name)
    if whole in names or any(w in names for w in words):
        return []
    best, found = 99, []
    for key in dict.fromkeys([whole] + words[:1]):
        if len(key) < 5:
            continue
        limit = 1 if len(key) < 7 else 2 if len(key) < 11 else 3
        for k, n in names.items():
            d = _dist(key, k, limit)
            if d <= limit and len(k) >= 5:
                if d < best:
                    best, found = d, []
                if d == best and n not in found:
                    found.append(n)
    return found[:2]


def med_flags(medications):
    """[{"index", "name", "suggest": [..]}] — panelda «... demoqchimisiz?» tugmasi uchun."""
    out = []
    for i, m in enumerate(medications or []):
        name = str(m.get("name") or "") if isinstance(m, dict) else ""
        if name and (s := suggest(name)):
            out.append({"index": i, "name": name, "suggest": s})
    return out


def unheard_names(medications, transcript):
    """AI o'zi «tuzatib» yozgan nomlar: transkripsiyada bunday so'z yo'q (qo'shimchalar hisobga olinadi)."""
    words = [_key(w) for w in re.split(r"[^\w'ʻʼ‘’`]+", transcript or "") if w]
    said = words + [a + b for a, b in zip(words, words[1:])]
    out = []
    for m in medications or []:
        name = str(m.get("name") or "") if isinstance(m, dict) else ""
        key = _key(re.split(r"[\s(,/+]+", name.strip())[0]) if name.strip() else ""
        if key and said and not any(w.startswith(key) for w in said):
            out.append(name)
    return out


def flag_text(f):
    return f"Dori nomi «{f['name']}» — {' yoki '.join(f['suggest'])} demoqchimisiz?"
