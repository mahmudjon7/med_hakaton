"""Bot uchun shifokor API: kalit bilan ulanish, audio -> AI-kotib yozuvi, Excel/JSON fayllar.

Hammasi X-Bot-Secret bilan himoyalangan (faqat bizning bot jarayoni). Shifokor (klinika, Telegram ID) juftligi
bo'yicha topiladi: kalitni boshqa klinika botiga yuborib bo'lmaydi, boshqa shifokorning yozuvini olib bo'lmaydi.
"""
import json
import re

from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from core.services.usage import record as record_usage
from core.exports import notes_xlsx_response
from core.models import Clinic, Doctor, DoctorBotKey, VisitNote
from core.services.audio_store import save_audio
from core.services.llm import LLMError
from core.services.secure import mask
from core.services.scribe_style import checks, draft_snapshot, style_examples
from core.views import _bot_secret_ok, _error, _rate_limited, get_service

USER_ID_RE = re.compile(r"^\d{1,20}$")
CODE_RE = re.compile(r"^QA-[A-Z0-9]{6}$")
AUDIO_MAX_BYTES = 15 * 1024 * 1024
TG_AUDIO = {"audio/ogg": "audio/ogg", "audio/mpeg": "audio/mp3", "audio/mp3": "audio/mp3", "audio/mp4": "audio/mp4",
            "audio/x-m4a": "audio/mp4", "audio/m4a": "audio/mp4", "audio/wav": "audio/wav", "audio/x-wav": "audio/wav",
            "audio/aac": "audio/aac", "audio/flac": "audio/flac", "audio/opus": "audio/ogg"}


def _clinic_and_user(data):
    clinic = Clinic.objects.filter(slug=str(data.get("clinic") or "")).first()
    user_id = str(data.get("user_id") or "")
    if clinic is None or not USER_ID_RE.match(user_id):
        return None, None
    return clinic, user_id


def _doctor(clinic, user_id):
    if not user_id:
        return None
    return (Doctor.objects.filter(specialty__clinic=clinic, telegram_user_id=user_id, active=True)
            .select_related("specialty").first())


def _guard(request):
    return None if _bot_secret_ok(request) else _error("Ruxsat yo'q", 403)


@csrf_exempt
@require_POST
def bot_link(request):
    """Shifokor paneldan olgan kalitni botga yubordi -> Telegram ID shifokorga bog'lanadi."""
    if (denied := _guard(request)) is not None:
        return denied
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return _error("JSON noto'g'ri", 400)
    clinic, user_id = _clinic_and_user(data)
    code = str(data.get("code") or "").strip().upper()
    if clinic is None or not CODE_RE.match(code):
        return _error("So'rov noto'g'ri", 400)
    if _rate_limited(f"botlink:{clinic.id}:{user_id}"):
        return _error("Juda ko'p urinish. Bir daqiqadan keyin qayta yuboring.", 429)
    key = DoctorBotKey.objects.filter(code=code, doctor__specialty__clinic=clinic).select_related("doctor").first()
    if key is None or not key.valid or not key.doctor.active:
        return JsonResponse({"ok": False, "error": "Kalit noto'g'ri yoki muddati o'tgan. Paneldan yangi kalit oling."})
    # Bir Telegram akkaunt shu klinikada faqat bitta shifokorga bog'lanadi
    Doctor.objects.filter(specialty__clinic=clinic, telegram_user_id=user_id).exclude(pk=key.doctor_id) \
        .update(telegram_user_id="")
    key.doctor.telegram_user_id = user_id
    key.doctor.save(update_fields=["telegram_user_id"])
    key.used_at = timezone.now()
    key.save(update_fields=["used_at"])
    return JsonResponse({"ok": True, "doctor": key.doctor.full_name, "specialty": key.doctor.specialty.name})


@csrf_exempt
@require_POST
def bot_unlink(request):
    if (denied := _guard(request)) is not None:
        return denied
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return _error("JSON noto'g'ri", 400)
    clinic, user_id = _clinic_and_user(data)
    if clinic is None:
        return _error("So'rov noto'g'ri", 400)
    n = Doctor.objects.filter(specialty__clinic=clinic, telegram_user_id=user_id).update(telegram_user_id="")
    return JsonResponse({"ok": bool(n)})


@csrf_exempt
@require_POST
def bot_scribe(request):
    """Ulangan shifokorning audiosi -> AI-kotib yozuvi (qoralama). Shifokor emas -> 403 not_doctor."""
    if (denied := _guard(request)) is not None:
        return denied
    clinic, user_id = _clinic_and_user(request.POST)
    if clinic is None:
        return _error("So'rov noto'g'ri", 400)
    doctor = _doctor(clinic, user_id)
    if doctor is None:
        return JsonResponse({"error": "not_doctor"}, status=403)
    if not clinic.service_ok:  # AI-kotib — obuna xizmati
        return _error("Klinika obunasi faol emas — AI-kotib vaqtincha ishlamaydi. Klinika admini bilan bog'laning.", 402)
    audio = request.FILES.get("audio")
    if audio is None:
        return _error("Audio yo'q", 400)
    mime = TG_AUDIO.get((request.POST.get("mime") or audio.content_type or "").split(";")[0].strip().lower())
    if mime is None:
        return _error("Bu audio formati qo'llab-quvvatlanmaydi (ovozli xabar, mp3, m4a, ogg, wav).", 400)
    if audio.size > AUDIO_MAX_BYTES:
        return _error("Audio juda katta (15 MB gacha).", 400)
    if _rate_limited(f"botscribe:{clinic.id}:{user_id}"):
        return _error("Juda ko'p so'rov. Bir daqiqadan keyin yuboring.", 429)
    try:
        style = style_examples(doctor)  # shu shifokor tuzatgan yozuvlardan uslub (tashxis — yo'q)
        kw = {"style": style} if style else {}
        audio_bytes = audio.read()
        result = get_service().llm.scribe(audio_bytes=audio_bytes, mime_type=mime, **kw)
    except LLMError:
        return _error("AI hozir javob bermadi. Bir daqiqadan keyin qayta yuboring.", 503)
    transcript_raw = result.pop("transcript_raw", "")
    record_usage(clinic, doctor, "telegram", result)
    if not (result.get("transcript") or "").strip():
        return _error("Audioda nutq topilmadi. Telefonni yaqinroq tutib qayta yozing.", 422)
    note = VisitNote(doctor=doctor, source="telegram", status=VisitNote.DRAFT, ai_draft=draft_snapshot(result))
    for key, value in result.items():
        if hasattr(note, key) and key not in ("source", "status"):
            setattr(note, key, value)
    note.save()
    rec = save_audio(clinic, doctor, audio_bytes, mime, transcript_raw, note=note)  # faqat klinika rozi bo'lsa
    return JsonResponse({"ok": True, "note_id": note.id, "summary": summary_text(note), "audio_saved": rec is not None})


def summary_text(note):
    """Botda ko'rsatiladigan qisqa yozuv (Telegram xabari, markdown'siz)."""
    v = note.vitals or {}
    lines = [f"📋 Tibbiy yozuv № {note.id} (qoralama)"]
    if note.patient_full_name or note.patient_birth:
        lines.append("👤 " + ", ".join(x for x in [note.patient_full_name, note.patient_birth, note.patient_gender] if x))
    # Pasport/JSHSHIR Telegram xabarida yashirin; to'liq qiymat — faqat JSON/Excel faylda va panelda
    ids = ", ".join(x for x in [f"pasport {mask(note.patient_passport)}" if note.patient_passport else "",
                                f"JSHSHIR {mask(note.patient_pinfl, 1, 2)}" if note.patient_pinfl else ""] if x)
    if ids:
        lines.append("🪪 " + ids)
    for label, val in [("Shikoyat", note.complaint), ("Ko'rik", note.examination)]:
        if val:
            lines.append(f"\n{label}:\n{val}")
    vit = ", ".join(f"{lbl}: {v[k]}" for k, lbl in VisitNote.VITALS if v.get(k))
    if vit:
        lines.append(f"\nKo'rsatkichlar: {vit}")
    if note.diagnosis:
        lines.append(f"\nTashxis: {note.diagnosis}" + (f" (MKB-10: {note.icd10})" if note.icd10 else ""))
    if note.medications:
        lines.append("\nDorilar:")
        lines += [f"- {' — '.join(x for x in [m.get('name'), m.get('dose'), m.get('how'), m.get('duration')] if x)}"
                  for m in note.medications]
    if note.tests_ordered:
        lines.append(f"\nTahlillar:\n{note.tests_ordered}")
    if note.allergies:
        lines.append(f"\nAllergiya: {note.allergies}")
    warn = checks(note)
    if warn:
        lines.append("\n⚠️ Tekshiring:\n" + "\n".join(f"- {w}" for w in warn))
    if note.next_visit:
        lines.append(f"\nKeyingi qabul: {note.next_visit}")
    lines.append("\n«✅ Bazaga saqlash» — yozuv tasdiqlanib bazaga yoziladi (panelda «Yozuvlar»da). "
                 "AI tashxis qo'ymaydi — faqat shifokor aytganini yozadi.")
    text = "\n".join(lines)
    return text if len(text) <= 3900 else text[:3890] + "…"


def _own_note(request, pk):
    clinic, user_id = _clinic_and_user(request.GET)
    if clinic is None:
        return None
    doctor = _doctor(clinic, user_id)
    if doctor is None:
        return None
    return VisitNote.objects.filter(pk=pk, doctor=doctor).first()


@require_GET
def bot_note_xlsx(request, pk):
    if (denied := _guard(request)) is not None:
        return denied
    note = _own_note(request, pk)
    if note is None:
        return _error("Topilmadi", 404)
    return notes_xlsx_response(VisitNote.objects.filter(pk=note.pk), filename_prefix=f"yozuv_{note.pk}")


@require_GET
def bot_note_json(request, pk):
    if (denied := _guard(request)) is not None:
        return denied
    note = _own_note(request, pk)
    if note is None:
        return _error("Topilmadi", 404)
    resp = HttpResponse(json.dumps(note.as_dict(), ensure_ascii=False, indent=2), content_type="application/json")
    resp["Content-Disposition"] = f'attachment; filename="yozuv_{note.pk}.json"'
    return resp


@csrf_exempt
@require_POST
def bot_note_save(request, pk):
    """Botdagi «✅ Bazaga saqlash»: shifokor o'z qoralamasini tasdiqlaydi (panelda «tasdiqlangan» bo'ladi)."""
    if (denied := _guard(request)) is not None:
        return denied
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return _error("JSON noto'g'ri", 400)
    clinic, user_id = _clinic_and_user(data)
    doctor = _doctor(clinic, user_id) if clinic else None
    note = VisitNote.objects.filter(pk=pk, doctor=doctor).first() if doctor else None
    if note is None:
        return _error("Topilmadi", 404)
    if note.status != VisitNote.FINAL:
        note.status = VisitNote.FINAL
        note.finalized_at = timezone.now()
        note.save(update_fields=["status", "finalized_at", "updated_at"])
    return JsonResponse({"ok": True, "note_id": note.pk})
