"""Desktop dastur / brauzer kengaytmasi API: kirish, ovoz -> yozuv, maydonlarga moslashtirish."""
import json

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

from core.models import ClinicStaff, DesktopToken, VisitNote
from core.tests.test_bot_doctor import env  # noqa: F401  (fixture)

FIELDS = [{"index": 1, "key": "f1", "label": "Жалобы", "kind": "multiline"},
          {"index": 2, "key": "f2", "label": "Jinsi", "kind": "select", "options": ["", "Erkak", "Ayol"]},
          {"index": 3, "key": "f3", "label": "МКБ-10", "kind": "text"},
          {"index": 4, "key": "f4", "label": "Izoh", "kind": "text"}]


def _account(doctor, username, password="Parol-12345"):
    user = get_user_model().objects.create_user(username, password=password)
    ClinicStaff.objects.create(user=user, clinic=doctor.specialty.clinic, role=ClinicStaff.DOCTOR, doctor=doctor)
    return user


def _login(client, username, password="Parol-12345"):
    return client.post("/api/desktop/login", json.dumps({"username": username, "password": password,
                                                         "client": "test"}), content_type="application/json")


def _bearer(token):
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def _scribe(client, token):
    f = SimpleUploadedFile("qabul.wav", b"RIFF" + b"\x00" * 4000, content_type="audio/wav")
    return client.post("/api/desktop/scribe", {"audio": f}, **_bearer(token))


def test_login_scribe_map_save(client, env, monkeypatch):  # noqa: F811
    monkeypatch.setattr("core.desktop_api.get_service", lambda: type("S", (), {"llm": env["fake"]}))
    _account(env["doc"], "dr_a")
    assert _login(client, "dr_a", "xato").status_code == 401
    r = _login(client, "dr_a")
    assert r.status_code == 200
    data = r.json()
    token = data["token"]
    assert data["doctor"] == env["doc"].full_name
    assert DesktopToken.objects.get().token_hash != token          # bazada xom token yo'q
    assert client.get("/api/desktop/me", **_bearer(token)).json()["doctor"] == env["doc"].full_name

    r = _scribe(client, token)
    assert r.status_code == 200 and env["fake"].calls == ["audio/wav"]
    note = VisitNote.objects.get(pk=r.json()["note_id"])
    assert note.source == "desktop" and note.status == "draft" and note.doctor == env["doc"]
    assert r.json()["note"]["icd10"] == "I10"

    r = client.post("/api/desktop/map", json.dumps({"note_id": note.pk, "fields": FIELDS, "ai": False}),
                    content_type="application/json", **_bearer(token))
    plan = {p["label"]: p for p in r.json()["plan"]}
    assert plan["Jinsi"]["value"] == "Ayol" and plan["МКБ-10"]["value"] == "I10"
    assert plan["Жалобы"]["source"] == "complaint" and plan["Izoh"]["value"] == ""

    assert client.post(f"/api/desktop/notes/{note.pk}/save", **_bearer(token)).json()["ok"]
    note.refresh_from_db()
    assert note.status == VisitNote.FINAL

    assert client.post("/api/desktop/logout", **_bearer(token)).json()["ok"]
    assert client.get("/api/desktop/me", **_bearer(token)).status_code == 401


def test_isolation_and_guards(client, env, monkeypatch):  # noqa: F811
    monkeypatch.setattr("core.desktop_api.get_service", lambda: type("S", (), {"llm": env["fake"]}))
    _account(env["doc"], "dr_a")
    _account(env["other"], "dr_b")
    ta, tb = _login(client, "dr_a").json()["token"], _login(client, "dr_b").json()["token"]
    note_a = _scribe(client, ta).json()["note_id"]
    # boshqa klinika shifokori A'ning yozuvini ololmaydi
    r = client.post("/api/desktop/map", json.dumps({"note_id": note_a, "fields": FIELDS, "ai": False}),
                    content_type="application/json", **_bearer(tb))
    assert r.status_code == 404
    assert client.post(f"/api/desktop/notes/{note_a}/save", **_bearer(tb)).status_code == 404
    # yozuvlar ro'yxati: bot (Telegram) yozuvi ham ko'rinadi, boshqa shifokorniki ko'rinmaydi
    VisitNote.objects.create(doctor=env["doc"], source="telegram", patient_full_name="Rizo")
    la = client.get("/api/desktop/notes", **_bearer(ta)).json()["notes"]
    assert [n["source"] for n in la] == ["Telegram", "Dastur"] and la[0]["patient"] == "Rizo"
    assert client.get("/api/desktop/notes", **_bearer(tb)).json()["notes"] == []
    assert client.get(f"/api/desktop/notes/{la[0]['id']}", **_bearer(ta)).json()["note_id"] == la[0]["id"]
    assert client.get(f"/api/desktop/notes/{note_a}", **_bearer(tb)).status_code == 404
    r = client.post("/api/desktop/map", json.dumps({"note_id": la[0]["id"], "fields": FIELDS, "ai": False}),
                    content_type="application/json", **_bearer(ta))
    assert r.status_code == 200
    assert client.get("/api/desktop/me").status_code == 401
    assert client.get("/api/desktop/me", **_bearer("qd_notogri")).status_code == 401
    # admin (shifokor emas) kira olmaydi
    admin = get_user_model().objects.create_user("adm", password="Parol-12345")
    ClinicStaff.objects.create(user=admin, clinic=env["ca"], role=ClinicStaff.ADMIN)
    assert _login(client, "adm").status_code == 403
    # shifokor o'chirilsa token ishlamaydi
    env["doc"].active = False
    env["doc"].save()
    assert client.get("/api/desktop/me", **_bearer(ta)).status_code == 401
    # noto'g'ri maydonlar
    r = client.post("/api/desktop/map", json.dumps({"note_id": note_a, "fields": "x"}),
                    content_type="application/json", **_bearer(tb))
    assert r.status_code == 400


def test_demo_login_only_when_open(client, db, settings):
    settings.DEMO_OPEN = False
    r = client.post("/api/desktop/login", json.dumps({"demo": True}), content_type="application/json")
    assert r.status_code == 403
    assert client.get("/api/desktop/config").json()["demo"] is False
    settings.DEMO_OPEN = True
    assert client.get("/api/desktop/config").json()["demo"] is True
    r = client.post("/api/desktop/login", json.dumps({"demo": True}), content_type="application/json")
    assert r.status_code == 200 and r.json()["token"].startswith("qd_")


def test_quiet_wav_is_normalized(client, env, monkeypatch):  # noqa: F811
    import io
    import math
    import wave
    from array import array

    from core.services.audio_level import normalize_wav
    seen = {}

    def fake_scribe(audio_bytes=None, mime_type=None, **kw):
        seen["audio"] = audio_bytes
        return env["fake"].scribe(audio_bytes=audio_bytes, mime_type=mime_type, **kw)
    monkeypatch.setattr("core.desktop_api.get_service",
                        lambda: type("S", (), {"llm": type("L", (), {"scribe": staticmethod(fake_scribe)})}))
    # 1 soniya, juda past (-35 dBFS, №8 yozuvdagidek) ovoz
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(array("h", (int(600 * math.sin(i / 8)) for i in range(16000))).tobytes())
    quiet = buf.getvalue()
    loud, gain = normalize_wav(quiet)
    assert gain > 30 and max(abs(x) for x in array("h", loud[44:])) > 20000
    assert normalize_wav(b"OggS-not-wav") == (b"OggS-not-wav", 1.0)

    _account(env["doc"], "dr_q")
    token = _login(client, "dr_q").json()["token"]
    r = client.post("/api/desktop/scribe", {"audio": SimpleUploadedFile("q.wav", quiet, content_type="audio/wav")},
                    **_bearer(token))
    assert r.status_code == 200
    assert seen["audio"] != quiet                                     # AI'ga kuchaytirilgani ketdi
    assert "Mikrofon juda past" in r.json()["checks"][0]


def test_extension_key_login(client, env):  # noqa: F811
    from core.models import ExtensionKey
    _account(env["doc"], "dr_k")
    key = ExtensionKey.issue(env["doc"])
    assert key.code.startswith("QK-") and len(key.code) == 12
    bad = client.post("/api/desktop/login", json.dumps({"key": "QK-AAAA-AAAA"}), content_type="application/json")
    assert bad.status_code == 401
    # foydalanuvchi kichik harf va tiresiz yozsa ham taniladi
    typed = key.code.lower().replace("-", " ")
    r = client.post("/api/desktop/login", json.dumps({"key": typed, "client": "chrome"}),
                    content_type="application/json")
    assert r.status_code == 200 and r.json()["doctor"] == env["doc"].full_name
    assert client.get("/api/desktop/me", **_bearer(r.json()["token"])).status_code == 200
    again = client.post("/api/desktop/login", json.dumps({"key": key.code}), content_type="application/json")
    assert again.status_code == 401                                   # bir martalik
    assert ExtensionKey.normalize("qk-abcd-efgh") == "QK-ABCD-EFGH" and ExtensionKey.normalize("123") == ""
