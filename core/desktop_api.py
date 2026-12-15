"""Desktop dastur va brauzer kengaytmasi uchun shifokor API.

Shifokor kiradi (panel logini/paroli yoki demo rejimda bir bosishda) -> token. Keyin:
  ovoz -> AI-kotib yozuvi (qoralama) -> ochiq forma maydonlariga moslashtirish rejasi.
Server hech qayerga (DMED va h.k.) hech narsa yubormaydi: maydonlarni dastur shifokor kompyuterida to'ldiradi,
«Saqlash»ni esa faqat shifokor bosadi.
"""
import io
import json

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.management import call_command
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from core.services.usage import record as record_usage
from core.bot_api import AUDIO_MAX_BYTES, TG_AUDIO
from core.models import ClinicStaff, DesktopToken, ExtensionKey, VisitNote
from core.services.audio_level import QUIET_GAIN, normalize_wav, trim_silence
from core.services.audio_store import save_audio
from core.services.field_map import build_plan
from core.services.llm import LLMError
from core.services.scribe_style import checks, draft_snapshot, style_examples
from core.views import _error, _rate_limited, get_service

MAX_FIELDS = 300
AUDIO_EXT = {"wav": "audio/wav", "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg", "mp3": "audio/mp3",
             "m4a": "audio/mp4", "mp4": "audio/mp4", "aac": "audio/aac", "flac": "audio/flac"}


def _json(request):
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _auth(request):
    """Authorization: Bearer <token> -> DesktopToken (shifokor faol, akkaunt faol, muddati o'tmagan) yoki None."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    tok = (DesktopToken.objects.filter(token_hash=DesktopToken.hash(header[7:].strip()), expires_at__gt=timezone.now())
           .select_related("user", "doctor__specialty__clinic").first())
    if tok is None or not tok.user.is_active or not tok.doctor.active:
        return None
    staff = ClinicStaff.objects.filter(user=tok.user).first()
    if staff is None or staff.doctor_id != tok.doctor_id:  # akkaunt boshqa shifokorga o'tkazilgan
        return None
    now = timezone.now()
    if tok.last_used_at is None or (now - tok.last_used_at).total_seconds() > 300:
        DesktopToken.objects.filter(pk=tok.pk).update(last_used_at=now)
    return tok


def _unauthorized():
    return JsonResponse({"error": "Qayta kiring (sessiya tugagan).", "code": "auth"}, status=401)


def _profile(doctor):
    clinic = doctor.specialty.clinic
    return {"doctor": doctor.full_name, "specialty": doctor.specialty.name, "clinic": clinic.name,
            "store_audio": clinic.store_audio}


@require_GET
def config(request):
    """Dastur ochilganda: demo tugmasini ko'rsatish kerakmi."""
    return JsonResponse({"ok": True, "demo": bool(settings.DEMO_OPEN), "name": "Qabul AI"})


@csrf_exempt
@require_POST
def login(request):
    data = _json(request)
    if data is None:
        return _error("JSON noto'g'ri", 400)
    if _rate_limited(f"desktop_login:{request.META.get('REMOTE_ADDR', '?')}"):
        return _error("Juda ko'p urinish. Bir daqiqadan keyin qayta urining.", 429)
    client = str(data.get("client") or "")[:40]
    if data.get("demo"):
        if not settings.DEMO_OPEN:
            return _error("Demo rejim yopiq.", 403)
        from core.demo import DEMO_USERS, demo_healthy
        if not demo_healthy("shifokor"):
            call_command("prepare_demo", owner=True, stdout=io.StringIO())
        user = get_user_model().objects.filter(username=DEMO_USERS["shifokor"], is_active=True).first()
    elif data.get("key") is not None:
        # Paneldan olingan kengaytma kaliti ("shaxsiy parol"): kalitdan shifokor taniladi, kalit ishlatiladi
        code = ExtensionKey.normalize(data.get("key"))
        key = (ExtensionKey.objects.filter(code=code, purpose=ExtensionKey.EXT).select_related("doctor").first()
               if code else None)
        if key is None or not key.valid:
            return _error("Kalit noto'g'ri yoki muddati o'tgan. Paneldan yangi kalit oling.", 401)
        staff = ClinicStaff.objects.filter(doctor=key.doctor).select_related("user").first()
        if staff is None or not staff.user.is_active:
            return _error("Bu shifokorga panel akkaunti ochilmagan. Klinika admini «Kirish» bo'limida ochadi.", 403)
        key.used_at = timezone.now()
        key.save(update_fields=["used_at"])
        user = staff.user
    else:
        username = str(data.get("username") or "").strip()[:150]
        password = str(data.get("password") or "")[:200]
        if not username or not password:
            return _error("Login va parolni kiriting.", 400)
        user = authenticate(request, username=username, password=password)
        if user is None:
            return _error("Login yoki parol noto'g'ri.", 401)
    staff = ClinicStaff.objects.filter(user=user).select_related("doctor__specialty__clinic").first() if user else None
    if staff is None or staff.doctor is None:
        return _error("Bu akkaunt shifokor emas. Shifokor login va parolini kiriting.", 403)
    if not staff.doctor.active:
        return _error("Shifokor faol emas. Klinika admini bilan bog'laning.", 403)
    token = DesktopToken.issue(user, staff.doctor, client=client)
    return JsonResponse({"ok": True, "token": token, **_profile(staff.doctor)})


@csrf_exempt
@require_POST
def logout(request):
    tok = _auth(request)
    if tok is not None:
        tok.delete()
    return JsonResponse({"ok": True})


@require_GET
def me(request):
    tok = _auth(request)
    if tok is None:
        return _unauthorized()
    return JsonResponse({"ok": True, **_profile(tok.doctor)})


@csrf_exempt
@require_POST
def scribe(request):
    """Qabul audiosi -> AI-kotib yozuvi (qoralama). Natija faqat shifokorning o'ziga qaytadi."""
    tok = _auth(request)
    if tok is None:
        return _unauthorized()
    doctor = tok.doctor
    clinic = doctor.specialty.clinic
    if not clinic.service_ok:
        return _error("Klinika obunasi faol emas — AI-kotib vaqtincha ishlamaydi.", 402)
    audio = request.FILES.get("audio")
    if audio is None:
        return _error("Audio yo'q", 400)
    mime = TG_AUDIO.get((audio.content_type or "").split(";")[0].strip().lower())
    if mime is None and "." in (audio.name or ""):
        mime = AUDIO_EXT.get(audio.name.rsplit(".", 1)[-1].lower())
    if mime is None:
        return _error("Bu audio formati qo'llab-quvvatlanmaydi (wav, mp3, ogg, m4a).", 400)
    if audio.size > AUDIO_MAX_BYTES:
        return _error("Audio juda katta (15 MB gacha, taxminan 7 daqiqa).", 400)
    if audio.size < 2000:
        return _error("Yozuv juda qisqa. Qayta yozing.", 400)
    if _rate_limited(f"desktop_scribe:{doctor.pk}"):
        return _error("Juda ko'p so'rov. Bir daqiqadan keyin yuboring.", 429)
    try:
        style = style_examples(doctor)
        kw = {"style": style} if style else {}
        audio_bytes = audio.read()
        loud, gain = normalize_wav(audio_bytes) if mime == "audio/wav" else (audio_bytes, 1.0)   # past mikrofon
        if mime == "audio/wav":
            loud, _ = trim_silence(loud)  # jimlik AI'ga yuborilmaydi (token tejash)
        result = get_service().llm.scribe(audio_bytes=loud, mime_type=mime, **kw)
    except LLMError:
        return _error("AI hozir javob bermadi. Bir daqiqadan keyin qayta urining.", 503)
    transcript_raw = result.pop("transcript_raw", "")
    record_usage(clinic, doctor, "desktop", result)
    if not (result.get("transcript") or "").strip():
        return _error("Audioda nutq topilmadi. Mikrofonni yaqinroq qo'yib qayta yozing.", 422)
    note = VisitNote(doctor=doctor, source="desktop", status=VisitNote.DRAFT, ai_draft=draft_snapshot(result),
                     created_by=tok.user)
    for key, value in result.items():
        if hasattr(note, key) and key not in ("source", "status"):
            setattr(note, key, value)
    note.save()
    rec = save_audio(clinic, doctor, audio_bytes, mime, transcript_raw, note=note)   # o'qitish uchun asl yozuv
    warn = checks(note)
    if gain >= QUIET_GAIN:
        warn.insert(0, "Mikrofon juda past yozdi — matnda xato bo'lishi mumkin. Mikrofonga yaqinroq gapiring "
                       "yoki Windows'da mikrofon balandligini oshiring.")
    return JsonResponse({"ok": True, "note_id": note.pk, "note": note.as_dict(), "checks": warn,
                         "audio_saved": rec is not None})


def _clean_fields(raw):
    if not isinstance(raw, list) or not raw or len(raw) > MAX_FIELDS:
        return None
    out = []
    for f in raw:
        if not isinstance(f, dict) or not isinstance(f.get("index"), int):
            return None
        opts = f.get("options") if isinstance(f.get("options"), list) else []
        out.append({"index": f["index"], "key": str(f.get("key") or "")[:300],
                    "label": str(f.get("label") or "")[:200],
                    "kind": str(f.get("kind") or "text")[:20],
                    "options": [str(o)[:120] for o in opts[:200]]})
    return out


@csrf_exempt
@require_POST
def map_fields(request):
    """Ochiq oynadagi maydonlar + yozuv -> "qaysi qiymat qaysi maydonga" rejasi (faqat taklif)."""
    tok = _auth(request)
    if tok is None:
        return _unauthorized()
    data = _json(request)
    if data is None:
        return _error("JSON noto'g'ri", 400)
    fields = _clean_fields(data.get("fields"))
    if fields is None:
        return _error("Maydonlar ro'yxati noto'g'ri.", 400)
    note = VisitNote.objects.filter(pk=data.get("note_id"), doctor=tok.doctor).first() \
        if isinstance(data.get("note_id"), int) else None
    if note is None:
        return _error("Yozuv topilmadi.", 404)
    if _rate_limited(f"desktop_map:{tok.doctor_id}"):
        return _error("Juda ko'p so'rov. Bir daqiqadan keyin urining.", 429)
    llm = get_service().llm if data.get("ai", True) else None
    plan = build_plan(fields, note, llm=llm)
    return JsonResponse({"ok": True, "plan": plan,
                         "matched": sum(1 for p in plan if p["value"]), "total": len(plan)})


@csrf_exempt
@require_POST
def note_save(request, pk):
    """«Yozuvni tasdiqlash»: shifokor qoralamani o'z bazamizda tasdiqlaydi (tashqi tizimga hech narsa ketmaydi)."""
    tok = _auth(request)
    if tok is None:
        return _unauthorized()
    note = VisitNote.objects.filter(pk=pk, doctor=tok.doctor).first()
    if note is None:
        return _error("Yozuv topilmadi.", 404)
    if note.status != VisitNote.FINAL:
        note.status = VisitNote.FINAL
        note.finalized_at = timezone.now()
        note.save(update_fields=["status", "finalized_at", "updated_at"])
    return JsonResponse({"ok": True, "note_id": note.pk})


SOURCE_SHORT = {"telegram": "Telegram", "desktop": "Dastur", "audio": "Panel", "text": "Panel", "103": "103"}


@require_GET
def notes(request):
    """Shifokorning oxirgi yozuvlari (bot, panel, dastur) — DMED'ni shulardan biri bo'yicha to'ldirish uchun."""
    tok = _auth(request)
    if tok is None:
        return _unauthorized()
    qs = (VisitNote.objects.filter(doctor=tok.doctor).select_related("booking__slot")
          .order_by("-created_at")[:30])
    today = timezone.localdate()
    items = []
    for n in qs:
        local = timezone.localtime(n.created_at)
        day = "bugun" if local.date() == today else local.strftime("%d.%m")
        items.append({"id": n.pk, "when": f"{day} {local:%H:%M}", "source": SOURCE_SHORT.get(n.source, n.source),
                      "patient": n.patient_label, "diagnosis": (n.diagnosis or "")[:80],
                      "final": n.status == VisitNote.FINAL})
    return JsonResponse({"ok": True, "notes": items})


@require_GET
def note_detail(request, pk):
    """Bitta yozuv (dastur oynasida qisqa ko'rinishi uchun)."""
    tok = _auth(request)
    if tok is None:
        return _unauthorized()
    note = VisitNote.objects.filter(pk=pk, doctor=tok.doctor).first()
    if note is None:
        return _error("Yozuv topilmadi.", 404)
    return JsonResponse({"ok": True, "note_id": note.pk, "note": note.as_dict(), "checks": checks(note)})
