"""Tool-loop testlari: Gemini mock qilingan, haqiqiy API chaqirilmaydi."""
import datetime as dt
import json

import pytest
from google.genai import errors, types

from core.models import Booking, Conversation, Message, Slot
from core.services.chat import FALLBACK_TECH, MAX_TOOL_ITERATIONS, ChatService, build_system_prompt
from core.services.llm import GeminiLLM, LLMError
from core.tests.conftest import MONDAY

TUESDAY = (MONDAY + dt.timedelta(days=1)).isoformat()


def call(_tool, **args):
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name=_tool, args=args))]))])


def text(t):
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(text=t)]))])


class FakeLLM:
    """Oldindan yozilgan javoblarni ketma-ket qaytaradi va kelgan so'rovlarni yozib boradi."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []

    def generate(self, contents, system_instruction):
        self.requests.append((list(contents), system_instruction))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item(contents) if callable(item) else item


def last_tool_result(contents):
    part = contents[-1].parts[0]
    return part.function_response.response["result"]


def test_system_prompt_has_date(now):
    p = build_system_prompt(now)
    assert "Bugun: 2026-12-07, dushanba" in p and "{" not in p


def test_full_booking_flow(clinic, now):
    """ism -> mutaxassis -> hujjat -> kun -> slot -> band qilish."""
    captured = {}

    def pick_slot(contents):
        res = last_tool_result(contents)
        captured["slot_id"] = res["requested_time"]["slot"]["slot_id"]
        return call("prepare_booking", slot_id=captured["slot_id"], patient_name="Ali Valiyev", phone="90 123 45 67")

    def ask_confirm(contents):
        res = last_tool_result(contents)
        assert res["ok"] and res["summary"]["time"] == "10:00" and res["summary"]["phone"] == "+998901234567"
        return text("Seshanba 10:00 bo'sh. Yozib qo'yaymi?")

    llm = FakeLLM([
        text("Assalomu alaykum! Ismingiz va telefon raqamingiz?"),
        call("list_specialties"),
        lambda c: call("get_required_docs", specialty_id=clinic["ter"].id),
        text("Terapevtga yozamiz. Pasport olib keling. Qaysi kun?"),
        lambda c: call("find_free_slots", specialty_id=clinic["ter"].id, date=TUESDAY, time="10:00"),
        pick_slot,
        ask_confirm,
        lambda c: call("book_slot", slot_id=captured["slot_id"], patient_name="Ali Valiyev", phone="90 123 45 67"),
        text("Yozildingiz!"),
    ])
    svc = ChatService(llm=llm)
    assert "Ismingiz" in svc.handle(clinic["clinic"], "web", "u" * 20, "salom", now=now)["reply"]
    svc.handle(clinic["clinic"], "web", "u" * 20, "Ali Valiyev, 90 123 45 67. Boshim og'riyapti", now=now)
    r = svc.handle(clinic["clinic"], "web", "u" * 20, "seshanba soat 10 da", now=now)
    assert r["booking"] is None
    r = svc.handle(clinic["clinic"], "web", "u" * 20, "ha", now=now)

    assert r["reply"] == "Yozildingiz!"
    assert r["booking"]["time"] == "10:00" and r["booking"]["date"] == TUESDAY
    b = Booking.objects.get()
    assert b.phone == "+998901234567" and b.channel == "web"
    assert Slot.objects.get(id=captured["slot_id"]).status == "booked"
    # tarix saqlanadi va keyingi so'rovda modelga beriladi
    last_contents = llm.requests[-1][0]
    assert last_contents[0].parts[0].text == "salom"
    assert Message.objects.filter(conversation__external_id="u" * 20).count() > 8


def test_tool_loop_limit(clinic, now):
    llm = FakeLLM([call("list_specialties")] * (MAX_TOOL_ITERATIONS + 2))
    r = ChatService(llm=llm).handle(clinic["clinic"], "web", "x" * 20, "salom", now=now)
    assert len(llm.requests) == MAX_TOOL_ITERATIONS
    assert r["reply"] == FALLBACK_TECH


def test_llm_error_returns_polite_message(clinic, now):
    r = ChatService(llm=FakeLLM([LLMError("boom")])).handle(clinic["clinic"], "web", "y" * 20, "salom", now=now)
    assert r == {"reply": FALLBACK_TECH, "booking": None}


def test_bad_tool_args_are_returned_to_model(clinic, now):
    llm = FakeLLM([call("find_free_slots", specialty_id=clinic["ter"].id, date="ertaga"), text("Qaysi sana?")])
    r = ChatService(llm=llm).handle(clinic["clinic"], "web", "z" * 20, "ertaga", now=now)
    assert r["reply"] == "Qaysi sana?"
    assert last_tool_result(llm.requests[1][0])["error"] == "invalid_arguments"


def test_history_is_limited_and_starts_with_user_text(clinic, now, settings):
    settings.CHAT_HISTORY_LIMIT = 3
    llm = FakeLLM([text("1"), call("list_specialties"), text("2"), text("3")])
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "h" * 20, "birinchi", now=now)
    svc.handle(clinic["clinic"], "web", "h" * 20, "ikkinchi", now=now)
    svc.handle(clinic["clinic"], "web", "h" * 20, "uchinchi", now=now)
    contents = llm.requests[-1][0]
    assert contents[0].role == "user" and contents[0].parts[0].text
    assert contents[-1].parts[0].text == "uchinchi"
    texts = [c for c in contents[:-1] if any(p.text for p in c.parts)]
    assert len(texts) <= 3  # faqat matnli xabarlar limitga kiradi
    assert any(p.function_call for c in contents for p in c.parts)  # tool chaqiruvi tushib qolmadi


def test_conversations_are_separated_by_channel(clinic, now):
    svc = ChatService(llm=FakeLLM([text("a"), text("b")]))
    svc.handle(clinic["clinic"], "web", "same_id_1234567890", "salom", now=now)
    svc.handle(clinic["clinic"], "telegram", "same_id_1234567890", "salom", now=now)
    assert Conversation.objects.count() == 2


# --- Gemini klienti: qayta urinish ---

class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, **kw):
        self.calls += 1
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)


def api_error(code):
    return errors.ClientError(code, {"error": {"code": code, "message": "x", "status": "RESOURCE_EXHAUSTED"}})


def test_retry_once_on_429():
    sleeps = []
    client = FakeClient([api_error(429), text("ok")])
    llm = GeminiLLM(model="test-model", client=client, sleep=sleeps.append, fallback_models=[])
    assert llm.generate([], "sys").text == "ok"
    assert client.models.calls == 2 and sleeps == [2.0]


def test_second_429_raises_llm_error():
    client = FakeClient([api_error(429), api_error(429)])
    llm = GeminiLLM(model="test-model", client=client, sleep=lambda s: None, fallback_models=[])
    with pytest.raises(LLMError):
        llm.generate([], "sys")
    assert client.models.calls == 2


def test_400_is_not_retried():
    client = FakeClient([api_error(400)])
    llm = GeminiLLM(model="test-model", client=client, sleep=lambda s: None, fallback_models=[])
    with pytest.raises(LLMError):
        llm.generate([], "sys")
    assert client.models.calls == 1


# --- /api/chat ---

@pytest.fixture
def fake_service(monkeypatch):
    class Svc:
        def __init__(self):
            self.calls = []

        def handle(self, clinic, channel, user_id, text):
            self.calls.append((clinic.slug, channel, user_id, text))
            return {"reply": "javob", "booking": None}

    from core.models import Clinic
    Clinic.objects.create(name="API klinika", slug="api")
    svc = Svc()
    monkeypatch.setattr("core.views.get_service", lambda: svc)
    return svc


def post(client, body, **headers):
    body = {"clinic": "api", **body}
    return client.post("/api/chat", data=json.dumps(body), content_type="application/json", **headers)


def test_api_web_ok(client, db, fake_service):
    r = post(client, {"channel": "web", "user_id": "a" * 32, "text": " salom "})
    assert r.status_code == 200 and r.json() == {"reply": "javob", "booking": None}
    assert fake_service.calls == [("api", "web", "a" * 32, "salom")]


def test_api_telegram_requires_secret(client, db, fake_service, settings):
    settings.BOT_SHARED_SECRET = "s3cret"
    body = {"channel": "telegram", "user_id": "12345", "text": "salom"}
    assert post(client, body).status_code == 403
    assert post(client, body, HTTP_X_BOT_SECRET="wrong").status_code == 403
    assert post(client, body, HTTP_X_BOT_SECRET="s3cret").status_code == 200


def test_api_validation(client, db, fake_service, settings):
    assert post(client, {"channel": "web", "user_id": "a" * 32, "text": "   "}).status_code == 400
    assert post(client, {"channel": "web", "user_id": "a" * 32, "text": "x" * 1001}).status_code == 400
    assert post(client, {"channel": "sms", "user_id": "a" * 32, "text": "hi"}).status_code == 400
    assert post(client, {"channel": "web", "user_id": "short", "text": "hi"}).status_code == 400
    assert client.post("/api/chat", data="{bad", content_type="application/json").status_code == 400
    assert client.get("/api/chat").status_code == 405
    assert fake_service.calls == []


def test_api_rate_limit(client, db, fake_service, settings):
    from django.core.cache import cache
    cache.clear()
    settings.CHAT_RATE_LIMIT_PER_MIN = 3
    codes = [post(client, {"channel": "web", "user_id": "r" * 32, "text": "hi"}).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    cache.clear()


def test_chat_page_renders(client, db):
    from core.models import Clinic
    Clinic.objects.create(name="Shifo Med", slug="shifo")
    r = client.get("/c/shifo/chat/")
    assert r.status_code == 200 and b"/api/chat" in r.content and "Shifo Med" in r.content.decode()
    assert client.get("/chat/")["Location"] == "/c/shifo/chat/"
    assert client.get("/c/yoq/chat/").status_code == 404


def test_missing_gemini_key_gives_polite_reply(clinic, now, settings):
    settings.GEMINI_API_KEY = ""
    settings.GEMINI_MODEL = "test-model"
    r = ChatService().handle(clinic["clinic"], "web", "k" * 20, "salom", now=now)
    assert r["reply"] == FALLBACK_TECH


def _tuesday_slot(clinic, hhmm="10:00"):
    h, m = map(int, hhmm.split(":"))
    return Slot.objects.get(doctor=clinic["d1"], date=TUESDAY, start_time=dt.time(h, m))


def test_book_without_confirmation_is_blocked(clinic, now):
    """Model tasdiqsiz darhol book_slot chaqirsa — band qilinmaydi, tasdiq talab qilinadi."""
    slot = _tuesday_slot(clinic)
    args = dict(slot_id=slot.id, patient_name="Ali", phone="901234567")
    llm = FakeLLM([call("book_slot", **args), text("Yozib qo'yaymi?"),
                   call("book_slot", **args), text("Yozildingiz")])
    svc = ChatService(llm=llm)
    r = svc.handle(clinic["clinic"], "web", "c" * 20, "seshanba 10:00 ga yozing", now=now)
    assert r["booking"] is None and not Booking.objects.exists()
    assert last_tool_result(llm.requests[1][0])["error"] == "confirmation_required"
    r = svc.handle(clinic["clinic"], "web", "c" * 20, "ha", now=now)
    assert r["booking"]["time"] == "10:00" and Booking.objects.count() == 1


def test_prepare_and_book_in_same_turn_is_blocked(clinic, now):
    slot = _tuesday_slot(clinic)
    args = dict(slot_id=slot.id, patient_name="Ali", phone="901234567")
    llm = FakeLLM([call("prepare_booking", **args), call("book_slot", **args), text("Tasdiqlaysizmi?")])
    r = ChatService(llm=llm).handle(clinic["clinic"], "web", "d" * 20, "yozing", now=now)
    assert r["booking"] is None and not Booking.objects.exists()


def test_confirmation_is_bound_to_prepared_slot(clinic, now):
    """Tasdiq boshqa slot uchun bo'lsa, band qilinmaydi."""
    a, b = _tuesday_slot(clinic, "10:00"), _tuesday_slot(clinic, "11:00")
    llm = FakeLLM([call("prepare_booking", slot_id=a.id, patient_name="Ali", phone="901234567"), text("10:00?"),
                   call("book_slot", slot_id=b.id, patient_name="Ali", phone="901234567"), text("11:00?")])
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "e" * 20, "10:00", now=now)
    r = svc.handle(clinic["clinic"], "web", "e" * 20, "ha", now=now)
    assert r["booking"] is None and not Booking.objects.exists()


def test_prepare_booking_reports_taken_slot_and_bad_phone(clinic, now):
    slot = _tuesday_slot(clinic)
    slot.status = "booked"
    slot.save()
    llm = FakeLLM([call("prepare_booking", slot_id=slot.id, patient_name="Ali", phone="901234567"),
                   call("prepare_booking", slot_id=slot.id, patient_name="Ali", phone="123"), text("ok")])
    ChatService(llm=llm).handle(clinic["clinic"], "web", "f" * 20, "10:00", now=now)
    assert last_tool_result(llm.requests[1][0])["error"] == "slot_taken"
    assert last_tool_result(llm.requests[2][0])["error"] == "invalid_phone"


def test_phone_is_remembered_from_text_and_put_in_prompt(clinic, now, settings):
    settings.CHAT_HISTORY_LIMIT = 2
    llm = FakeLLM([text("ok")] * 6)
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "m" * 20, "raqamim +998 94 027 76 47", now=now)
    for t in ("terapevt", "Ad6145252", "1-dekabr", "9:00"):
        svc.handle(clinic["clinic"], "web", "m" * 20, t, now=now)
    conv = Conversation.objects.get(external_id="m" * 20)
    assert conv.patient_phone == "+998940277647"  # pasportga o'xshash matn telefonni almashtirmadi
    prompt = llm.requests[-1][1]
    assert "Telefon: +998940277647" in prompt
    assert all("+998 94" not in (c.parts[0].text or "") for c in llm.requests[-1][0])  # xabar tarixdan chiqqan


def test_save_patient_info_tool(clinic, now):
    llm = FakeLLM([call("save_patient_info", name="Muhammadrizo", phone="94 027 76 47"), text("Rahmat"),
                   call("save_patient_info", phone="Ad6145252"), text("Xato")])
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "p" * 20, "Muhammadrizo 940277647", now=now)
    assert "Ism: Muhammadrizo" in llm.requests[1][1]  # keyingi chaqiruvda prompt yangilandi
    svc.handle(clinic["clinic"], "web", "p" * 20, "Ad6145252", now=now)
    assert last_tool_result(llm.requests[3][0])["error"] == "invalid_phone"
    conv = Conversation.objects.get(external_id="p" * 20)
    assert (conv.patient_name, conv.patient_phone) == ("Muhammadrizo", "+998940277647")


def test_too_far_date(clinic, now):
    from core.services.tools import dispatch
    far = (now.date() + dt.timedelta(days=90)).isoformat()
    r = dispatch("find_free_slots", {"specialty_id": clinic["ter"].id, "date": far}, {"now": now})
    assert r["day_status"] == "too_far"


def test_429_switches_to_fallback_model_without_sleep():
    sleeps = []
    client = FakeClient([api_error(429), text("zaxira")])
    llm = GeminiLLM(model="asosiy", client=client, sleep=sleeps.append, fallback_models=["zaxira-model"])
    assert llm.generate([], "sys").text == "zaxira"
    assert client.models.calls == 2 and sleeps == []


def test_all_models_exhausted_raises():
    client = FakeClient([api_error(429), api_error(429), api_error(429)])
    llm = GeminiLLM(model="a", client=client, sleep=lambda s: None, fallback_models=["b"])
    with pytest.raises(LLMError):
        llm.generate([], "sys")
    assert client.models.calls == 3  # a, b, b (backoff bilan)


def test_failed_turn_is_removed_from_history(clinic, now):
    llm = FakeLLM([text("Yozib qo'yaymi?"), call("list_specialties"), LLMError("429"), text("Yozildi")])
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "q" * 20, "10:00 ga", now=now)
    assert svc.handle(clinic["clinic"], "web", "q" * 20, "ha", now=now)["reply"] == FALLBACK_TECH
    svc.handle(clinic["clinic"], "web", "q" * 20, "ha", now=now)
    texts = [p.text for c in llm.requests[-1][0] for p in c.parts if p.text]
    assert texts == ["10:00 ga", "Yozib qo'yaymi?", "ha"]  # ikki marta "ha" emas


def test_yes_to_question_naming_the_time_books_without_second_confirmation(clinic, now):
    """AI vaqtni aytib so'radi ("09:00 ga yozib qo'yaymi?"), bemor "ha" dedi — qayta so'ramay band qiladi."""
    slot = _tuesday_slot(clinic, "09:00")
    args = dict(slot_id=slot.id, patient_name="Ali", phone="901234567")
    llm = FakeLLM([text("Seshanba soat 09:00 bo'sh. Yozib qo'yaymi?"), call("book_slot", **args), text("Yozildingiz!")])
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "y" * 20, "seshanba ertalab", now=now)
    r = svc.handle(clinic["clinic"], "web", "y" * 20, "ha, yozib qo'ying", now=now)
    assert r["booking"] and r["booking"]["time"] == "09:00"


@pytest.mark.parametrize("answer", ["ha lekin 10:00 da", "boshqa vaqt", "10:30", "yo'q"])
def test_conditional_or_negative_answer_is_not_confirmation(clinic, now, answer):
    slot = _tuesday_slot(clinic, "09:00")
    args = dict(slot_id=slot.id, patient_name="Ali", phone="901234567")
    llm = FakeLLM([text("Seshanba soat 09:00 bo'sh. Yozib qo'yaymi?"), call("book_slot", **args), text("?")])
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "n" * 20, "seshanba ertalab", now=now)
    r = svc.handle(clinic["clinic"], "web", "n" * 20, answer, now=now)
    assert r["booking"] is None and not Booking.objects.exists()


def test_yes_to_question_about_other_time_is_not_confirmation(clinic, now):
    slot = _tuesday_slot(clinic, "11:00")
    args = dict(slot_id=slot.id, patient_name="Ali", phone="901234567")
    llm = FakeLLM([text("09:00 ga yozib qo'yaymi?"), call("book_slot", **args), text("?")])
    svc = ChatService(llm=llm)
    svc.handle(clinic["clinic"], "web", "o" * 20, "ertalab", now=now)
    assert svc.handle(clinic["clinic"], "web", "o" * 20, "ha", now=now)["booking"] is None


def test_gemini_client_has_timeout(settings):
    settings.GEMINI_API_KEY = "test-key"
    llm = GeminiLLM(model="m")
    assert llm.client._api_client._http_options.timeout == 30000


def test_second_key_continues_when_first_is_exhausted():
    """1-kalit limiti tugadi (429) — suhbat 2-kalit bilan davom etadi, kutmasdan."""
    k1, k2 = FakeClient([api_error(429)]), FakeClient([text("davom etamiz")])
    sleeps = []
    llm = GeminiLLM(model="m", clients=[k1, k2], sleep=sleeps.append, fallback_models=[])
    assert llm.generate([], "sys").text == "davom etamiz"
    assert k1.models.calls == 1 and k2.models.calls == 1 and sleeps == []


@pytest.mark.parametrize("code", [401, 403, 503])
def test_bad_or_down_key_falls_back(code):
    k1, k2 = FakeClient([api_error(code), api_error(code)]), FakeClient([text("ok")])
    llm = GeminiLLM(model="m", clients=[k1, k2], sleep=lambda s: None, fallback_models=[])
    assert llm.generate([], "sys").text == "ok"


def test_bad_request_does_not_switch_keys():
    k1, k2 = FakeClient([api_error(400)]), FakeClient([text("ok")])
    llm = GeminiLLM(model="m", clients=[k1, k2], sleep=lambda s: None, fallback_models=[])
    with pytest.raises(LLMError):
        llm.generate([], "sys")
    assert k2.models.calls == 0


def test_keys_then_models_order():
    k1 = FakeClient([api_error(429), api_error(429)])
    k2 = FakeClient([api_error(429), text("k2-zaxira-model")])
    llm = GeminiLLM(model="a", clients=[k1, k2], sleep=lambda s: None, fallback_models=["b"])
    assert llm.generate([], "sys").text == "k2-zaxira-model"
    assert k1.models.calls == 2 and k2.models.calls == 2


def test_keys_from_settings(settings):
    settings.GEMINI_API_KEYS = "kalit-1, kalit-2, kalit-1"
    llm = GeminiLLM(model="m")
    assert len(llm.clients) == 2  # takrorlar olib tashlanadi
    settings.GEMINI_API_KEYS = ""
    settings.GEMINI_API_KEY = "yolgiz"
    assert len(GeminiLLM(model="m").clients) == 1
