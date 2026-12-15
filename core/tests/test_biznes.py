"""Biznes panel: AI sarfini yozish, bepul sinov -> obuna, xarajat va prognoz."""
from types import SimpleNamespace

from django.contrib.auth import get_user_model

from core.models import AIUsage, Clinic
from core.services.llm import usage_of
from core.services.usage import cost_usd, record
from core.tests.test_bot_doctor import env  # noqa: F401  (fixture)


def test_usage_of_reads_gemini_tokens():
    um = SimpleNamespace(prompt_token_count=20000, candidates_token_count=900, thoughts_token_count=100,
                         prompt_tokens_details=[SimpleNamespace(modality="MediaModality.AUDIO", token_count=19200),
                                                SimpleNamespace(modality="TEXT", token_count=800)])
    u = usage_of(SimpleNamespace(usage_metadata=um), "gemini-x")
    assert u == {"model": "gemini-x", "in": 20000, "out": 1000, "audio_tokens": 19200}


def test_record_and_cost(env):  # noqa: F811
    clinic = env["doc"].specialty.clinic
    result = {"transcript": "x", "usage": {"model": "m", "in": 20000, "out": 1000, "audio_tokens": 19200}}
    rec = record(clinic, env["doc"], "panel", result)
    assert "usage" not in result and rec.audio_seconds == 600 and rec.input_tokens == 20000
    p = {"in": 1.0, "audio": 2.0, "out": 4.0, "rate": 12000}
    # 800 matn * 1 + 19200 audio * 2 + 1000 chiqish * 4 = 43200 / 1e6
    assert abs(cost_usd(20000, 1000, 600, p) - 0.0432) < 1e-9
    assert cost_usd(1, 1, 1, None) is None


def test_trial_extend_and_biznes_page(client, env, settings):  # noqa: F811
    settings.AI_PRICE_IN, settings.AI_PRICE_AUDIO_IN, settings.AI_PRICE_OUT, settings.USD_UZS = "1", "2", "4", "12000"
    get_user_model().objects.create_superuser("owner_b", password="x-test-pass-123")
    client.login(username="owner_b", password="x-test-pass-123")
    clinic = env["doc"].specialty.clinic
    clinic.monthly_price = 500000
    clinic.save()
    client.post(f"/super/clinics/{clinic.pk}/trial/")
    clinic.refresh_from_db()
    assert clinic.plan == Clinic.TRIAL and clinic.days_left >= 28
    AIUsage.objects.create(clinic=clinic, source="panel", input_tokens=20000, output_tokens=1000, audio_seconds=600)
    page = client.get("/super/biznes/?doctors=5&visits=20&minutes=11&days=24").content.decode()
    assert "bepul sinov" in page and "26 400" in page.replace("\xa0", " ")  # 5 shifokor * 20 qabul * 24 kun * 11 daqiqa
    client.post(f"/super/clinics/{clinic.pk}/extend/")
    clinic.refresh_from_db()
    assert clinic.plan == Clinic.PAID
    page = client.get("/super/biznes/").content.decode()
    assert "500 000" in page.replace("\xa0", " ") and "114,05" in page  # MRR va prognoz $
    # Shifokor foydasi (sukut): 2 soat / 11 daq = 10 bemor; 10 * 40 000 * 24 = 9 600 000; 20 shifokor sof = 187 000 000
    t = page.replace("\xa0", " ")
    assert "+10" in t and "9 600 000" in t and "9 350 000" in t and "187 000 000" in t


def test_trim_silence_keeps_speech_drops_long_pauses():
    import io, math, wave
    from array import array
    from core.services.audio_level import trim_silence
    rate = 16000
    def tone(sec):
        return array("h", (int(8000 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(int(rate * sec))))
    def quiet(sec):
        return array("h", [0] * int(rate * sec))
    s = tone(3) + quiet(20) + tone(3) + quiet(30)   # 6 s gap, 50 s jimlik
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(s.tobytes())
    out, removed = trim_silence(buf.getvalue())
    with wave.open(io.BytesIO(out)) as w:
        kept = w.getnframes() / rate
    assert 6 <= kept <= 10 and removed >= 45            # gap saqlandi, jimlik ketdi
    silent = io.BytesIO()
    with wave.open(silent, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(quiet(10).tobytes())
    assert trim_silence(silent.getvalue())[1] == 0      # umuman gap yo'q — tegmaymiz (AI o'zi aytadi)
