"""Kunlik hisobot: raqamlar KODDA hisoblanadi, AI faqat ularni odam tilida (ovoz chiqarib o'qishga qulay) aytadi.

AI ishlamasa ham hisobot bor: fallback_text() xuddi shu faktlardan oddiy matn tuzadi.
"""
import datetime as dt
import hashlib
import json
from collections import Counter

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from core.models import Booking, Clinic, EmergencyCall, VisitNote
from core.services.llm import LLMError

WEEKDAYS = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]

SYSTEM = (
    "Siz Qabul AI — klinika xodimlari uchun yordamchisiz. Sizga bitta kunning faktlari (JSON) beriladi. "
    "Shu faktlar asosida o'zbek tilida (lotin yozuvida) qisqa kunlik hisobot ayting: 4-8 jumla, xuddi "
    "hamkasbga og'zaki aytayotgandek, ovoz chiqarib o'qishga qulay. Qoidalar: faqat berilgan raqam va "
    "ma'lumotlarni ishlating, hech narsani o'ylab topmang; bemor ismlarini aytmang; tashxis qo'ymang va "
    "davolash bo'yicha maslahat bermang; markdown, ro'yxat belgisi va emoji ishlatmang. Agar tasdiqlanmagan "
    "qoralamalar bo'lsa — ularni tekshirishni eslatib qo'ying. Ertangi kun bo'yicha ma'lumot bo'lsa, oxirida ayting. "
    "Nolga teng yoki bo'sh ko'rsatkichlarni, faktlarda yo'q narsalarni umuman tilga olmang; sanani bir marta "
    "qisqa ayting; «sun'iy intellekt» o'rniga «AI-kotib» deng."
)
QUESTION_RULES = (
    " Endi foydalanuvchi savol beradi: faqat faktlar asosida 1-4 jumlada javob bering. Faktlarda javob bo'lmasa, "
    "«Bu ma'lumot hisobotda yo'q» deng."
)


def _day_label(day):
    today = timezone.localdate()
    name = "bugun" if day == today else ("kecha" if day == today - dt.timedelta(days=1) else "")
    base = f"{day:%d.%m.%Y}, {WEEKDAYS[day.weekday()]}"
    return f"{name} ({base})" if name else base


def _notes_of_day(notes_qs, day):
    return notes_qs.filter(Q(booking__slot__date=day) | Q(booking__isnull=True, created_at__date=day))


def _note_facts(notes_qs, day):
    notes = list(_notes_of_day(notes_qs, day))
    final = [n for n in notes if n.status == VisitNote.FINAL]
    dx = Counter(n.diagnosis.strip()[:60] for n in final if n.diagnosis.strip())
    older_drafts = notes_qs.filter(status=VisitNote.DRAFT).exclude(pk__in=[n.pk for n in notes]).count()
    by_source = Counter(n.get_source_display() for n in notes)
    return {
        "ai_kotib_yozuvlari": len(notes),
        "tasdiqlangan": len(final),
        "tasdiqlanmagan_qoralama": len(notes) - len(final),
        "oldingi_kunlardan_qolgan_qoralama": older_drafts,
        "eng_kop_tashxislar": [{"tashxis": k, "soni": v} for k, v in dx.most_common(5)],
        "manbalar": dict(by_source),
    }


def _booking_facts(bookings_qs, day):
    active = bookings_qs.filter(slot__date=day, status=Booking.ACTIVE)
    tomorrow = day + dt.timedelta(days=1)
    t_qs = bookings_qs.filter(slot__date=tomorrow, status=Booking.ACTIVE).order_by("slot__start_time")
    first = t_qs.select_related("slot").first()
    return {
        "qabulga_yozilganlar": active.count(),
        "yozuvi_tuzilgan_qabullar": active.filter(note__isnull=False).count(),
        "bekor_qilinganlar": bookings_qs.filter(slot__date=day, status=Booking.CANCELLED).count(),
        "ertaga_yozilganlar": t_qs.count(),
        "ertaga_birinchi_qabul": first.slot.start_time.strftime("%H:%M") if first else "",
    }


def _call_facts(calls_qs, day):
    calls = list(calls_qs.filter(received_at__date=day).select_related("note"))
    outcomes = Counter(c.get_outcome_display() for c in calls if c.outcome)
    durations = [(c.closed_at - c.received_at).total_seconds() / 60 for c in calls if c.closed_at]
    return {
        "chaqiruvlar": len(calls),
        "shoshilinch": sum(1 for c in calls if c.priority == EmergencyCall.URGENT),
        "yopilmagan_chaqiruvlar": sum(1 for c in calls if not c.closed_at),
        "natijalar": dict(outcomes),
        "shifoxonaga_olib_ketilgan": sum(1 for c in calls if c.outcome == EmergencyCall.HOSPITAL),
        "ortacha_davomiylik_daqiqa": round(sum(durations) / len(durations)) if durations else None,
        "eng_kop_sabablar": [{"sabab": k, "soni": v} for k, v in
                             Counter((c.reason or "").strip()[:60] for c in calls if (c.reason or "").strip())
                             .most_common(5)],
    }


def doctor_facts(doctor, day=None):
    day = day or timezone.localdate()
    clinic = doctor.specialty.clinic
    facts = {"kim_uchun": f"shifokor {doctor.full_name} ({doctor.specialty.name})", "klinika": clinic.name,
             "kun": _day_label(day)}
    if clinic.kind == Clinic.AMBULANCE:
        facts.update(_call_facts(EmergencyCall.objects.filter(doctor=doctor), day))
    else:
        facts.update(_booking_facts(Booking.objects.filter(slot__doctor=doctor), day))
    facts.update(_note_facts(VisitNote.objects.filter(doctor=doctor), day))
    return facts


def clinic_facts(clinic, day=None):
    day = day or timezone.localdate()
    facts = {"kim_uchun": f"{clinic.name} admini (butun klinika)", "kun": _day_label(day)}
    if clinic.kind == Clinic.AMBULANCE:
        calls = EmergencyCall.objects.filter(doctor__specialty__clinic=clinic)
        facts.update(_call_facts(calls, day))
        per = Counter(c.doctor.full_name for c in calls.filter(received_at__date=day).select_related("doctor"))
        facts["brigadalar_boyicha"] = [{"shifokor": k, "chaqiruvlar": v} for k, v in per.most_common()]
    else:
        bookings = Booking.objects.filter(slot__doctor__specialty__clinic=clinic)
        facts.update(_booking_facts(bookings, day))
        per = Counter(b.slot.doctor.full_name for b in
                      bookings.filter(slot__date=day, status=Booking.ACTIVE).select_related("slot__doctor"))
        facts["shifokorlar_boyicha_qabullar"] = [{"shifokor": k, "qabullar": v} for k, v in per.most_common(10)]
    notes = VisitNote.objects.filter(doctor__specialty__clinic=clinic)
    facts.update(_note_facts(notes, day))
    drafts = Counter(n.doctor.full_name for n in _notes_of_day(notes, day).filter(status=VisitNote.DRAFT)
                     .select_related("doctor") if n.doctor_id)
    facts["qoralamasi_bor_shifokorlar"] = [{"shifokor": k, "qoralama": v} for k, v in drafts.most_common(10)]
    return facts


def fallback_text(f):
    """AI ishlamasa: xuddi shu faktlardan oddiy hisobot (hech narsa qo'shilmaydi)."""
    parts = [f"{f['kun'].capitalize()} hisoboti."]
    if "chaqiruvlar" in f:
        parts.append(f"Chaqiruvlar: {f['chaqiruvlar']} ta, shundan shoshilinch {f['shoshilinch']} ta.")
        if f["shifoxonaga_olib_ketilgan"]:
            parts.append(f"Shifoxonaga olib ketilgan: {f['shifoxonaga_olib_ketilgan']} ta.")
        if f["yopilmagan_chaqiruvlar"]:
            parts.append(f"Yopilmagan chaqiruvlar: {f['yopilmagan_chaqiruvlar']} ta.")
        if f["ortacha_davomiylik_daqiqa"] is not None:
            parts.append(f"Bir chaqiruvga o'rtacha {f['ortacha_davomiylik_daqiqa']} daqiqa ketdi.")
    if "qabulga_yozilganlar" in f:
        parts.append(f"Qabulga yozilganlar: {f['qabulga_yozilganlar']} ta, yozuvi tuzilgani "
                     f"{f['yozuvi_tuzilgan_qabullar']} ta.")
        if f["bekor_qilinganlar"]:
            parts.append(f"Bekor qilingan: {f['bekor_qilinganlar']} ta.")
    parts.append(f"AI-kotib yozuvlari: {f['ai_kotib_yozuvlari']} ta, tasdiqlangan {f['tasdiqlangan']} ta.")
    drafts = f["tasdiqlanmagan_qoralama"] + f["oldingi_kunlardan_qolgan_qoralama"]
    if drafts:
        parts.append(f"Tekshirilishi kerak bo'lgan qoralamalar: {drafts} ta.")
    if f.get("ertaga_yozilganlar"):
        first = f" birinchisi soat {f['ertaga_birinchi_qabul']} da" if f.get("ertaga_birinchi_qabul") else ""
        parts.append(f"Ertaga {f['ertaga_yozilganlar']} ta qabul,{first}.")
    return " ".join(parts)


def summarize(facts, question="", writer=None):
    """-> (matn, ai_ishladimi). Bir xil faktlar uchun AI javobi 10 daqiqa keshda (kvotani tejash)."""
    question = (question or "").strip()[:300]
    payload = json.dumps(facts, ensure_ascii=False, sort_keys=True)
    key = "daily:" + hashlib.sha256((payload + "|" + question).encode()).hexdigest()
    cached = cache.get(key)
    if cached:
        return cached, True
    try:
        if writer is None:
            from core.services.text_ai import get_writer
            writer = get_writer()
        system = SYSTEM + (QUESTION_RULES if question else "")
        prompt = f"<faktlar>\n{payload}\n</faktlar>" + (f"\n\nSavol: {question}" if question else "")
        text = writer.write(system, prompt)[:2000]
    except LLMError:
        return ("AI hozir javob bermadi — savolga keyinroq javob beraman." if question
                else fallback_text(facts)), False
    cache.set(key, text, 600)
    return text, True
