"""Ovozli chat: /api/voice (audio -> matn -> AI suhbat) va transkripsiya."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from core.models import Clinic
from core.services.chat import FALLBACK_TECH
from core.services.llm import GeminiLLM, LLMError
from core.tests.test_chat import FakeClient, api_error, text
from core.views import NO_SPEECH, VOICE_MAX_BYTES

WAV = b"RIFF" + b"\x00" * 200


class FakeLLM:
    def __init__(self, transcript="boshim og'riyapti", error=None):
        self.transcript, self.error, self.calls = transcript, error, []

    def transcribe(self, audio, mime):
        self.calls.append((len(audio), mime))
        if self.error:
            raise self.error
        return self.transcript


class FakeService:
    def __init__(self, llm):
        self.llm, self.handled = llm, []

    def handle(self, clinic, channel, user_id, text):
        self.handled.append((clinic.slug, channel, user_id, text))
        return {"reply": "Terapevtga yozamiz.", "booking": None}


@pytest.fixture
def voice(db, monkeypatch, settings):
    from django.core.cache import cache
    cache.clear()
    settings.BOT_SHARED_SECRET = "s3"
    Clinic.objects.create(name="Ovoz klinika", slug="ovoz")
    holder = {}

    def setup(**kw):
        svc = FakeService(FakeLLM(**kw))
        monkeypatch.setattr("core.views.get_service", lambda: svc)
        holder["svc"] = svc
        return svc
    yield setup
    cache.clear()


def post(client, audio=WAV, mime="audio/wav", headers=None, **fields):
    data = {"clinic": "ovoz", "channel": "web", "user_id": "v" * 20, **fields}
    if audio is not None:
        data["audio"] = SimpleUploadedFile("voice.wav", audio, content_type=mime)
    return client.post("/api/voice", data=data, **(headers or {}))


def test_voice_goes_through_normal_chat(client, voice):
    svc = voice()
    r = post(client)
    assert r.status_code == 200
    assert r.json() == {"transcript": "boshim og'riyapti", "reply": "Terapevtga yozamiz.", "booking": None}
    assert svc.handled == [("ovoz", "web", "v" * 20, "boshim og'riyapti")]
    assert svc.llm.calls == [(len(WAV), "audio/wav")]


def test_no_speech_does_not_call_chat(client, voice):
    svc = voice(transcript="")
    r = post(client).json()
    assert r["reply"] == NO_SPEECH and r["transcript"] == "" and svc.handled == []


def test_transcription_error_is_polite(client, voice):
    svc = voice(error=LLMError("429"))
    assert post(client).json()["reply"] == FALLBACK_TECH and svc.handled == []


def test_voice_validation(client, voice):
    svc = voice()
    assert post(client, audio=None).status_code == 400
    assert post(client, mime="video/mp4").status_code == 400
    assert post(client, audio=b"x" * (VOICE_MAX_BYTES + 1)).status_code == 400
    assert post(client, user_id="qisqa").status_code == 400
    assert post(client, clinic="yoq").status_code == 404
    assert svc.llm.calls == []


def test_telegram_voice_needs_secret(client, voice):
    voice()
    assert post(client, mime="audio/ogg", channel="telegram", user_id="123").status_code == 403
    r = post(client, mime="audio/ogg", channel="telegram", user_id="123", headers={"HTTP_X_BOT_SECRET": "s3"})
    assert r.status_code == 200


def test_stopped_clinic_does_not_transcribe(client, voice):
    svc = voice()
    Clinic.objects.filter(slug="ovoz").update(active=False)
    post(client)
    assert svc.llm.calls == []


def test_transcribe_uses_fallback_and_detects_silence():
    client = FakeClient([api_error(429), text("ertaga kelsam bo'ladimi")])
    llm = GeminiLLM(model="a", client=client, sleep=lambda s: None, fallback_models=["b"])
    assert llm.transcribe(WAV, "audio/wav") == "ertaga kelsam bo'ladimi"
    silent = GeminiLLM(model="a", client=FakeClient([text("[BO'SH]")]), sleep=lambda s: None, fallback_models=[])
    assert silent.transcribe(WAV, "audio/wav") == ""


def test_site_has_mic_and_voice_reply_toggle(client, db):
    from core.models import Doctor, Specialty
    c = Clinic.objects.create(name="Mic klinika", slug="mic")
    Doctor.objects.create(full_name="Dr. M", specialty=Specialty.objects.create(clinic=c, name="Terapevt"))
    for url in ("/k/mic/", "/c/mic/chat/"):
        page = client.get(url).content.decode()
        assert 'id="aiMic"' in page and 'id="aiSpeak"' in page and "/api/voice" in page, url
