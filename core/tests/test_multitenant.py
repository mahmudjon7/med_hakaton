"""Klinikalar bir-biridan ajratilgan: ma'lumot, bot, panel, obuna. Va super panel."""
import datetime as dt
import json

import pytest
from django.contrib.auth.models import User
from django.utils import timezone

from core.models import Booking, Clinic, ClinicStaff, Conversation, Doctor, Slot, Specialty
from core.services import scheduling
from core.services.chat import ChatService
from core.services.tools import dispatch
from core.tests.test_chat import FakeLLM, text


def make_clinic(slug, doctor_name):
    c = Clinic.objects.create(name=f"Klinika {slug}", slug=slug, address=f"{slug} manzil")
    sp = Specialty.objects.create(clinic=c, name="Terapevt", required_docs="- Pasport")
    d = Doctor.objects.create(full_name=doctor_name, specialty=sp)
    scheduling.generate_slots(d, timezone.localdate(), 5)
    return c, sp, d


@pytest.fixture
def two(db):
    return make_clinic("a", "Dr. A"), make_clinic("b", "Dr. B")


def tomorrow_slot(doctor):
    day = timezone.localdate() + dt.timedelta(days=1)
    while day.weekday() == 6:
        day += dt.timedelta(days=1)
    return Slot.objects.filter(doctor=doctor, date=day, status="free").order_by("start_time").first()


def test_tools_see_only_own_clinic(two):
    (ca, sa, da), (cb, sb, db_) = two
    ctx = {"clinic": ca}
    assert [s["id"] for s in dispatch("list_specialties", {}, ctx)["specialties"]] == [sa.id]
    assert dispatch("get_required_docs", {"specialty_id": sb.id}, ctx)["error"] == "invalid_arguments"
    other = tomorrow_slot(db_)
    conv = Conversation.objects.create(clinic=ca, channel="web", external_id="x" * 20)
    r = dispatch("prepare_booking", {"slot_id": other.id, "patient_name": "Ali", "phone": "901234567"},
                 {"clinic": ca, "conversation": conv, "user_msg_id": 1})
    assert r["error"] == "slot_not_found"
    r = dispatch("book_slot", {"slot_id": other.id, "patient_name": "Ali", "phone": "901234567"}, {"clinic": ca})
    assert r["error"] == "slot_not_found" and not Booking.objects.exists()


def test_same_user_id_different_clinics_are_separate(two):
    (ca, *_), (cb, *_) = two
    svc = ChatService(llm=FakeLLM([text("a"), text("b")]))
    svc.handle(ca, "telegram", "777", "salom")
    svc.handle(cb, "telegram", "777", "salom")
    assert Conversation.objects.filter(external_id="777").count() == 2


def test_prompt_uses_clinic_name_and_address(two):
    (ca, *_), _ = two
    llm = FakeLLM([text("ok")])
    ChatService(llm=llm).handle(ca, "web", "p" * 20, "salom")
    assert "Klinika a" in llm.requests[0][1] and "a manzil" in llm.requests[0][1]


def test_stopped_or_expired_clinic_does_not_call_ai(two):
    (ca, *_), (cb, *_) = two
    ca.active = False
    ca.save()
    cb.paid_until = timezone.localdate() - dt.timedelta(days=1)
    cb.save()
    llm = FakeLLM([])
    for c in (ca, cb):
        r = ChatService(llm=llm).handle(c, "web", "q" * 20, "salom")
        assert "vaqtincha to'xtatilgan" in r["reply"]
    assert llm.requests == []


def test_cancel_by_phone_only_in_own_clinic(two):
    (ca, sa, da), (cb, sb, db_) = two
    scheduling.book_slot(tomorrow_slot(db_).id, "B bemor", "+998901234567")
    assert scheduling.cancel_booking(phone="+998901234567", clinic=ca)["error"] == "booking_not_found"
    assert scheduling.cancel_booking(phone="+998901234567", clinic=cb)["ok"]


def test_api_requires_known_clinic(client, db):
    body = {"clinic": "yoq", "channel": "web", "user_id": "a" * 20, "text": "salom"}
    r = client.post("/api/chat", data=json.dumps(body), content_type="application/json")
    assert r.status_code == 404


def test_api_bots_requires_secret(client, db, settings):
    settings.BOT_SHARED_SECRET = "s3"
    Clinic.objects.create(name="X", slug="x", telegram_bot_token="123456:" + "A" * 35)
    Clinic.objects.create(name="Y", slug="y")
    assert client.get("/api/bots").status_code == 403
    r = client.get("/api/bots", HTTP_X_BOT_SECRET="s3").json()
    assert [b["clinic"] for b in r["bots"]] == ["x"]


# --- klinika paneli izolyatsiyasi ---

def login_as(client, clinic, username):
    u = User.objects.create_user(username, password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=clinic)
    client.force_login(u)
    return u


def test_panel_admin_sees_only_own_clinic(client, two):
    (ca, sa, da), (cb, sb, db_) = two
    scheduling.book_slot(tomorrow_slot(db_).id, "B klinika bemori", "+998901234567")
    login_as(client, ca, "admin_a")
    assert "B klinika bemori" not in client.get("/panel/").content.decode()
    assert "Dr. B" not in client.get("/panel/doctors/").content.decode()
    for url in [f"/panel/doctors/{db_.id}/edit/", f"/panel/doctors/{db_.id}/schedule/",
                f"/panel/specialties/{sb.id}/edit/"]:
        assert client.get(url).status_code == 404, url
    assert client.post(f"/panel/doctors/{db_.id}/delete/").status_code == 404
    b = Booking.objects.get()
    assert client.post(f"/panel/bookings/{b.id}/cancel/").status_code == 404
    b.refresh_from_db()
    assert b.status == "active"
    assert client.post(f"/panel/slots/{tomorrow_slot(db_).id}/toggle/").status_code == 404


def test_new_specialty_created_in_own_clinic(client, two):
    (ca, sa, da), (cb, sb, db_) = two
    login_as(client, ca, "admin_a")
    client.post("/panel/doctors/new/", {
        "full_name": "Dr. Yangi", "specialty_name": "terapevt", "slot_minutes": 30, "work_start": "09:00",
        "work_end": "12:00", "lunch_start": "", "lunch_end": "", "work_days": ["0", "1"], "active": "on"})
    assert Doctor.objects.get(full_name="Dr. Yangi").specialty == sa  # B ning "Terapevt"i emas


def test_expired_clinic_panel_shows_banner(client, two):
    (ca, *_), _ = two
    ca.paid_until = timezone.localdate() - dt.timedelta(days=3)
    ca.save()
    login_as(client, ca, "admin_a")
    assert "Obuna muddati" in client.get("/panel/").content.decode()


# --- super panel ---

@pytest.fixture
def owner(client, db):
    u = User.objects.create_superuser("owner", password="x-test-pass-123")
    client.force_login(u)
    return u


def test_super_panel_only_for_superuser(client, two):
    (ca, *_), _ = two
    assert client.get("/super/").status_code == 302
    login_as(client, ca, "admin_a")
    r = client.get("/super/")
    assert r.status_code == 302 and r["Location"] == "/panel/"


def test_super_create_clinic_with_admin(client, owner, monkeypatch):
    monkeypatch.setattr("superpanel.forms.telegram_get_me", lambda token: "shifo_test_bot")
    r = client.post("/super/clinics/new/", {
        "name": "Shifo Med", "slug": "shifo", "address": "Chilonzor", "phone": "+998712000000",
        "monthly_price": "500000", "paid_until": "", "active": "on",
        "telegram_bot_token": "123456789:" + "A" * 35, "notes": "", "admin-username": "shifo_admin"})
    c = Clinic.objects.get(slug="shifo")
    assert r.status_code == 302 and c.telegram_bot_username == "shifo_test_bot"
    page = client.get(r["Location"]).content.decode()
    assert "shifo_admin" in page and "Parol</dt>" in page
    assert ClinicStaff.objects.get(user__username="shifo_admin").clinic == c
    assert "Parol</dt>" not in client.get(r["Location"]).content.decode()  # parol faqat bir marta


def test_super_rejects_bad_or_duplicate_token(client, owner, monkeypatch, two):
    (ca, *_), _ = two
    ca.telegram_bot_token = "123456789:" + "B" * 35
    ca.save()
    monkeypatch.setattr("superpanel.forms.telegram_get_me", lambda token: None)
    base = {"name": "Z", "slug": "z", "active": "on", "admin-username": "z_admin"}
    r = client.post("/super/clinics/new/", {**base, "telegram_bot_token": "notatoken"})
    assert "Token formati" in r.content.decode()
    r = client.post("/super/clinics/new/", {**base, "telegram_bot_token": ca.telegram_bot_token})
    assert "allaqachon" in r.content.decode()
    r = client.post("/super/clinics/new/", {**base, "telegram_bot_token": "123456789:" + "C" * 35})
    assert "qabul qilmadi" in r.content.decode()
    assert not Clinic.objects.filter(slug="z").exists()


def test_super_enter_clinic_panel(client, owner, two):
    (ca, *_), (cb, *_) = two
    assert client.get("/panel/")["Location"] == "/super/"
    client.post(f"/super/clinics/{cb.id}/enter/")
    page = client.get("/panel/doctors/").content.decode()
    assert "Dr. B" in page and "Dr. A" not in page


def test_super_extend_and_toggle(client, owner, two):
    (ca, *_), _ = two
    ca.paid_until = timezone.localdate() - dt.timedelta(days=10)  # muddati o'tgan: bugundan +1 oy
    ca.save()
    client.post(f"/super/clinics/{ca.id}/extend/")
    ca.refresh_from_db()
    assert ca.paid_until > timezone.localdate() + dt.timedelta(days=27) and ca.service_ok
    client.post(f"/super/clinics/{ca.id}/toggle/")
    ca.refresh_from_db()
    assert not ca.active and not ca.service_ok


def test_super_admin_password_reset(client, owner, two):
    (ca, *_), _ = two
    u = User.objects.create_user("admin_a", password="old-pass-123")
    st = ClinicStaff.objects.create(user=u, clinic=ca)
    client.post(f"/super/clinics/{ca.id}/admins/{st.id}/reset/")
    u.refresh_from_db()
    assert not u.check_password("old-pass-123")


def test_super_dashboard_lists_clinics(client, owner, two):
    page = client.get("/super/").content.decode()
    assert "Klinika a" in page and "Klinika b" in page


def test_prompt_lists_only_staffed_specialties_of_own_clinic(two):
    (ca, sa, da), (cb, sb, db_) = two
    Specialty.objects.create(clinic=cb, name="Nevrolog")
    Doctor.objects.create(full_name="Dr. N", specialty=Specialty.objects.get(clinic=cb, name="Nevrolog"))
    Specialty.objects.create(clinic=ca, name="Bo'sh mutaxassislik")  # shifokorsiz
    llm = FakeLLM([text("ok")])
    ChatService(llm=llm).handle(ca, "web", "s" * 20, "boshim og'riyapti")
    prompt = llm.requests[0][1]
    assert "faqat shular bor): Terapevt." in prompt
    assert "Nevrolog" not in prompt and "Bo'sh mutaxassislik" not in prompt


def test_admin_url_opens_web_admin_panel(client, two):
    (ca, *_), _ = two
    r = client.get("/admin/")
    assert r.status_code == 302 and r["Location"] == "/panel/"           # kirmagan -> panel login orqali
    assert client.get("/admin")["Location"] == "/admin/"
    assert client.get("/admin/login/")["Location"] == "/panel/"          # eski Django admin havolalari ham
    owner = User.objects.create_superuser("boss", password="x-test-pass-123")
    client.force_login(owner)
    assert client.get("/admin/")["Location"] == "/super/"
    assert client.get("/django-admin/").status_code == 200              # texnik admin yangi manzilda
    login_as(client, ca, "admin_a")
    assert client.get("/admin/")["Location"] == "/panel/"
    assert client.get("/django-admin/").status_code == 302              # klinika admini kira olmaydi


def test_prepare_demo_creates_jury_accounts(db, monkeypatch):
    from django.core.management import call_command
    monkeypatch.setenv("JURY_PASSWORD", "jury-test-pass-123")
    call_command("prepare_demo", "--owner")
    demo = Clinic.objects.get(slug="demo")
    jury = User.objects.get(username="hakam")
    assert jury.check_password("jury-test-pass-123") and not jury.is_staff and jury.clinic_staff.clinic == demo
    assert User.objects.get(username="hakam_platforma").is_superuser
    assert demo.service_ok and Doctor.objects.filter(specialty__clinic=demo).count() == 3
    n = Booking.objects.count()
    call_command("prepare_demo")              # qayta ishga tushirish demo qabullarni o'chirmaydi
    assert Booking.objects.count() == n


def test_prompt_contains_clinic_required_docs(two):
    (ca, sa, da), _ = two
    sa.required_docs = "- Pasport yoki ID karta\n- EKG natijasi (bo'lsa)"
    sa.save()
    llm = FakeLLM([text("ok")])
    ChatService(llm=llm).handle(ca, "web", "d" * 20, "qanday hujjat kerak?")
    assert "- Terapevt: Pasport yoki ID karta; EKG natijasi (bo'lsa)" in llm.requests[0][1]
