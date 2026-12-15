"""Gipoteza sinovi: shifokor-mentor ssenariysi bo'yicha 5 ta qabul.

Har bir qabul ikki usulda o'lchanadi: (A) DMED formasini qo'lda to'ldirish, (B) SI yozuvini tekshirib tasdiqlash.
Mezon: vaqt kamida 50% tejaladi va dozalarda birorta xato yo'q. Dozalar kutilgan qiymat bilan avtomatik solishtiriladi.
"""
import re

from .dose_check import dose_numbers

SCENARIOS = [
    {
        "id": 1, "title": "Terapevt — gastrit", "lines": [
            ("Shifokor", "Assalomu alaykum, keling. Nima bezovta qilyapti?"),
            ("Bemor", "Bir haftadan beri ovqatdan keyin oshqozonim og'riyapti, jig'ildon qaynaydi."),
            ("Shifokor", "Ko'ngil aynishi, qusish bo'ldimi? Oldin shunaqa bo'lganmi?"),
            ("Bemor", "Ozgina ko'nglim ayniydi, qusish yo'q. Ikki yil oldin gastrit deyishgan."),
            ("Shifokor", "Qorinning yuqori qismida bosganda og'riq bor. Bosim bir yuz yigirma ga sakson."),
            ("Shifokor", "Gastrit qo'zg'algan. Omeprazol yigirma milligramm, kuniga bir marta, ertalab nonushtadan oldin, o'n to'rt kun."),
            ("Shifokor", "Achchiq va qovurilgan ovqatni to'xtating. Ikki haftadan keyin qayta keling."),
        ],
        "meds": [{"name": "Omeprazol", "dose": "20 mg", "how": "kuniga 1 marta, nonushtadan oldin", "duration": "14 kun"}],
        "vitals": {"bp": "120/80"},
    },
    {
        "id": 2, "title": "Kardiolog — arterial gipertenziya", "lines": [
            ("Shifokor", "Xush kelibsiz. Qanday shikoyat bilan keldingiz?"),
            ("Bemor", "Bir oydan beri boshim og'riydi, ayniqsa ertalab. Ensam og'ir bo'ladi."),
            ("Shifokor", "Bosim bir yuz oltmish ga yuz. Puls sakson sakkiz."),
            ("Shifokor", "Arterial gipertenziya. Amlodipin besh milligramm, kuniga bir marta, ertalab, doimiy."),
            ("Shifokor", "Tuzni kamaytiring, har kuni bosimni o'lchab daftarga yozing. Bir oydan keyin nazoratga keling."),
        ],
        "meds": [{"name": "Amlodipin", "dose": "5 mg", "how": "kuniga 1 marta, ertalab", "duration": "doimiy"}],
        "vitals": {"bp": "160/100", "pulse": "88"},
    },
    {
        "id": 3, "title": "LOR — angina", "lines": [
            ("Shifokor", "Keling, nima bo'ldi?"),
            ("Bemor", "Uch kundan beri tomog'im og'riyapti, yutinish qiyin, isitmam bor."),
            ("Shifokor", "Harorat o'ttiz sakkiz butun besh. Bodomsimon bezlarda yiringli qoplama bor."),
            ("Shifokor", "Bu angina. Amoksitsillin besh yuz milligramm, kuniga uch marta, yetti kun."),
            ("Shifokor", "Paratsetamol besh yuz milligramm, harorat o'ttiz sakkiz yarimdan oshsa, kuniga uch martagacha."),
            ("Shifokor", "Ko'p iliq suyuqlik iching. Bir haftadan keyin ko'rikka keling."),
        ],
        "meds": [
            {"name": "Amoksitsillin", "dose": "500 mg", "how": "kuniga 3 marta", "duration": "7 kun"},
            {"name": "Paratsetamol", "dose": "500 mg", "how": "harorat 38,5 dan oshsa, kuniga 3 martagacha", "duration": ""},
        ],
        "vitals": {"temp": "38.5"},
    },
    {
        "id": 4, "title": "Endokrinolog — 2-tur qandli diabet", "lines": [
            ("Shifokor", "Assalomu alaykum. Tahlillaringizni olib keldingizmi?"),
            ("Bemor", "Ha. Oxirgi paytda ko'p suv ichyapman, tez-tez siyishga boraman."),
            ("Shifokor", "Och qoringa qand to'qqiz butun ikki. Vazn to'qson besh kilogramm."),
            ("Shifokor", "Ikkinchi tur qandli diabet. Metformin besh yuz milligramm, kuniga ikki marta, ovqat bilan."),
            ("Shifokor", "Shirinlik va oq nonni kamaytiring, har kuni o'ttiz daqiqa yuring. Uch oydan keyin glikirlangan gemoglobin tahlili bilan keling."),
        ],
        "meds": [{"name": "Metformin", "dose": "500 mg", "how": "kuniga 2 marta, ovqat bilan", "duration": "doimiy"}],
        "vitals": {"weight": "95"},
    },
    {
        "id": 5, "title": "Pediatr — o'tkir bronxit", "lines": [
            ("Shifokor", "Salom, bolaga nima bo'ldi?"),
            ("Bemor", "Besh kundan beri yo'taladi, avval quruq edi, endi balg'am chiqyapti. Yoshi yetti da."),
            ("Shifokor", "O'pkada quruq xirillashlar eshitilyapti. Harorat o'ttiz yetti butun ikki."),
            ("Shifokor", "O'tkir bronxit. Ambroksol o'n besh milligramm, kuniga uch marta, besh kun."),
            ("Shifokor", "Setirizin besh milligramm, kechqurun bir marta, yetti kun. Xonani tez-tez shamollating."),
            ("Shifokor", "Nafas qisishi bo'lsa darhol keling. Besh kundan keyin qayta ko'ramiz."),
        ],
        "meds": [
            {"name": "Ambroksol", "dose": "15 mg", "how": "kuniga 3 marta", "duration": "5 kun"},
            {"name": "Setirizin", "dose": "5 mg", "how": "kechqurun 1 marta", "duration": "7 kun"},
        ],
        "vitals": {"temp": "37.2"},
    },
]
BY_ID = {s["id"]: s for s in SCENARIOS}


def scenario_text(s):
    return "\n".join(f"{who}: {text}" for who, text in s["lines"])


def _key(name):
    n = re.sub(r"[^a-z]", "", (name or "").lower().replace("ts", "c").replace("ks", "x"))
    return n[:5]


def compare_meds(expected, given):
    """Dorilar va dozalarni solishtirish -> (doza xatolari soni, izohlar ro'yxati)."""
    errors, notes = 0, []
    given = [m for m in (given or []) if isinstance(m, dict) and (m.get("name") or m.get("dose"))]
    used = set()
    for exp in expected:
        match = next((i for i, g in enumerate(given) if i not in used and _key(g.get("name")) == _key(exp["name"])), None)
        if match is None:
            errors += 1
            notes.append(f"{exp['name']} {exp['dose']} — yozilmagan")
            continue
        used.add(match)
        got = given[match]
        if sorted(dose_numbers(got.get("dose"))) != sorted(dose_numbers(exp["dose"])):
            errors += 1
            notes.append(f"{exp['name']}: doza «{got.get('dose') or '—'}», to'g'risi {exp['dose']}")
    for i, g in enumerate(given):
        if i not in used:
            errors += 1
            notes.append(f"Ortiqcha dori: {g.get('name') or '?'} {g.get('dose') or ''}".strip())
    return errors, notes
