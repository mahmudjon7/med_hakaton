"""Bosh sahifadagi AI: manzil bo'yicha eng yaqin klinikaga yo'naltirish va suhbatni klinikaga o'tkazish."""
import json

import pytest
from google.genai import types

from core.models import Clinic, Conversation, Doctor, Specialty
from core.services import router
from core.services.chat import ChatService
from core.services.router import RouterService, haversine_km
from core.tests.test_chat import call, text
from superpanel.forms import parse_location

UID = "u" * 20


class FakeLLM:
    """Router va klinika chati uchun umumiy: ketma-ket javoblar, so'rovlarni yozib boradi."""

    def __init__(self, script):
        self.script, self.requests = list(script), []

    def generate(self, contents, system_instruction, tool_declarations=None, force_tool=None):
        self.requests.append({"contents": list(contents), "prompt": system_instruction,
                              "router": tool_declarations is not None, "force": force_tool})
        item = self.script.pop(0)
        return item(contents) if callable(item) else item


def make_clinic(slug, name, lat, lng, specs=("Terapevt",), district=""):
    c = Clinic.objects.create(name=name, slug=slug, address=f"{name} manzili", district=district,
                              latitude=lat, longitude=lng, phone="+998710000000")
    for s in specs:
        sp = Specialty.objects.create(clinic=c, name=s)
        Doctor.objects.create(full_name=f"Dr. {s} {slug}", specialty=sp)
    return c


@pytest.fixture
def net(db):
    return {
        "chilonzor": make_clinic("chilonzor", "Chilonzor klinikasi", 41.2756, 69.2040, ("Terapevt",), "Chilonzor tumani"),
        "yunusobod": make_clinic("yunusobod", "Yunusobod klinikasi", 41.3445, 69.2840,
                                 ("Terapevt", "Tish shifokori"), "Yunusobod tumani"),
        "sergeli": make_clinic("sergeli", "Sergeli klinikasi", 41.2270, 69.2190, ("Terapevt",), "Sergeli tumani"),
    }


def run_router(llm, user_text, location=None):
    svc = RouterService(lambda: llm)
    return svc.handle(ChatService(llm=llm), "web", UID, user_text, location=location)


def tool_result(contents):
    return contents[-1].parts[0].function_response.response["result"]


def test_haversine():
    assert 9 < haversine_km(41.2756, 69.2040, 41.3445, 69.2840) < 11


def test_nearest_by_estimated_coords_and_specialty(net):
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("Eng yaqini Yunusobod klinikasi, taxminan 1 km. Shu klinikaga yozilamizmi?")

    # joy kodning ro'yxatida yo'q -> modelning taxminiy koordinatasi ishlatiladi
    llm = FakeLLM([call("find_nearest_clinics", place="Bog'ishamol mahallasi", lat=41.35, lng=69.29,
                        specialty="Tish shifokori"), after_tool])
    out = run_router(llm, "Tishim og'riyapti, Bog'ishamol mahallasida turaman")
    assert out["options"][0]["name"] == "Yunusobod klinikasi" and "clinic" not in out
    r = seen["r"]
    assert r["clinics"][0]["slug"] == "yunusobod" and r["clinics"][0]["has_specialty"]
    assert r["distance_source"] == "address_estimate" and "distance_km" in r["clinics"][0]
    # tish shifokori yo'q klinikalar keyin
    assert all(not c["has_specialty"] for c in r["clinics"][1:])
    # klinikalar ro'yxati promptda, router tool'lari bilan chaqirilgan
    assert "Sergeli klinikasi" in llm.requests[0]["prompt"] and llm.requests[0]["router"]


def test_gps_location_wins_over_model_guess(net):
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("Sergeli klinikasi eng yaqin.")

    # model Yunusobodni taxmin qilsa ham, bemor yuborgan GPS (Sergeli) ishlatiladi
    llm = FakeLLM([call("find_nearest_clinics", place="", lat=41.35, lng=69.29), after_tool])
    run_router(llm, "📍 Joylashuvimni yubordim", location={"lat": 41.2280, "lng": 69.2200})
    assert seen["r"]["distance_source"] == "gps" and seen["r"]["clinics"][0]["slug"] == "sergeli"
    assert seen["r"]["clinics"][0]["distance_km"] < 1
    conv = Conversation.objects.get(clinic=None)
    assert conv.user_lat == pytest.approx(41.228)
    assert "JOYLASHUVINI YUBORGAN" in llm.requests[0]["prompt"]


def test_place_lookup_beats_model_guess(net):
    """Model noto'g'ri koordinata bersa ham (Moskva), kod "Sergeli"ni o'z ro'yxatidan topadi."""
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("ok")

    llm = FakeLLM([call("find_nearest_clinics", place="Sergeli 6-mavze", lat=55.75, lng=37.61), after_tool])
    run_router(llm, "Sergelida turaman", location={"lat": "abc", "lng": 1})
    r = seen["r"]
    assert r["distance_source"] == "place_lookup" and r["clinics"][0]["slug"] == "sergeli"
    assert r["clinics"][0]["distance_km"] < 2


def test_unknown_place_and_bad_coords_fall_back_to_text_match(net):
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("ok")

    Clinic.objects.filter(slug="chilonzor").update(district="Qatortol mavzesi")
    llm = FakeLLM([call("find_nearest_clinics", place="Qatortol", lat=55.75, lng=37.61), after_tool])
    run_router(llm, "Qatortolda turaman")
    r = seen["r"]
    assert r["distance_source"] == "none" and "distance_km" not in r["clinics"][0]
    assert r["clinics"][0]["slug"] == "chilonzor"  # so'z mosligi bo'yicha


@pytest.mark.parametrize("phrase,expected", [
    ("Buyuk Ipak Yo'li metrosi yaqinida turaman", "buyuk ipak yoli"),
    ("Chilonzor metrosi yonida", "chilonzor metrosi"),
    ("Chilonzor 9-kvartal", "chilonzor"),
    ("Mirzo Ulug'bek tumani", "mirzo ulugbek"),
    ("Я живу в Юнусабаде", "юнусабад"),
    ("Bolam isitmalayapti, Sergelida turamiz", "sergeli"),
    ("Chilonzordagi uyimga yaqin", "chilonzor"),
    ("Yunusobodga yaqinroq bo'lsin", "yunusobod"),
    ("Sergelikda", None),  # boshqa so'z — tanilmaydi
    ("Юнусабад", "юнусабад"),
    ("Samarqand shahri", "samarqand"),
    ("uyim yaqinida", None),
])
def test_places_lookup(phrase, expected):
    from core.services import places
    got = places.lookup(phrase)
    assert (got[2] if got else None) == expected


def test_select_clinic_hands_off_to_clinic_chat(net):
    """1-xabar: manzil -> taklif. 2-xabar: "ha" -> select_clinic -> klinika registratori javob beradi."""
    llm = FakeLLM([
        call("find_nearest_clinics", place="Yunusobod", lat=41.35, lng=69.29),
        text("Eng yaqini Yunusobod klinikasi. Shu klinikaga yozilamizmi?"),
        call("select_clinic", slug="yunusobod"),
        text("Yunusobod klinikasi registratoriman. Qaysi kun qulay?"),  # klinika ChatService javobi
    ])
    run_router(llm, "Boshim og'riyapti, ismim Ali, +998 90 123 45 67, Yunusobodda turaman")
    out = run_router(llm, "ha")
    assert out["clinic"]["slug"] == "yunusobod" and "registratori" in out["reply"]
    clinic_req = llm.requests[-1]
    assert not clinic_req["router"] and "Yunusobod klinikasi" in clinic_req["prompt"]
    # klinika AI suhbat tarixini ko'radi (shikoyat va router taklifi), tool chaqiruvlarisiz
    hist = [p.text for c in clinic_req["contents"] for p in c.parts if p.text]
    assert hist[0].startswith("Boshim og'riyapti") and any("bo'sh vaqtlarini tekshirib" in h for h in hist) and hist[-1] == "ha"
    assert not any(p.function_call or p.function_response for c in clinic_req["contents"] for p in c.parts)
    conv = Conversation.objects.get(clinic=net["yunusobod"], external_id=UID)
    assert conv.patient_phone == "+998901234567"


def test_select_unknown_clinic_is_rejected(net):
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("Kechirasiz")

    llm = FakeLLM([call("select_clinic", slug="yoq-klinika"), after_tool])
    out = run_router(llm, "ha")
    assert seen["r"]["error"] == "clinic_not_found" and "clinic" not in out


def test_inactive_clinic_not_offered(net):
    Clinic.objects.filter(slug="yunusobod").update(active=False)
    assert "yunusobod" not in [c.slug for c in router.public_clinics()]


def test_api_router_mode(client, net, monkeypatch):
    # joylashuv yuborilgan: model qidirmasa ham kod qidiruvni majburlaydi
    llm = FakeLLM([text("Qaysi tumanda yashaysiz?"), call("find_nearest_clinics", place=""),
                   text("Eng yaqini Chilonzor klinikasi.")])
    monkeypatch.setattr("core.views._router", RouterService(lambda: llm))
    monkeypatch.setattr("core.views._service", ChatService(llm=llm))
    r = client.post("/api/chat", json.dumps({"clinic": "", "channel": "web", "user_id": UID, "text": "Boshim og'riyapti",
                                             "location": {"lat": 41.3, "lng": 69.25}}), content_type="application/json")
    assert r.status_code == 200 and r.json()["options"][0]["recommended"] and r.json()["closing"]
    assert Conversation.objects.get(clinic=None).user_lat == pytest.approx(41.3)
    bad = client.post("/api/chat", json.dumps({"clinic": "", "channel": "web", "user_id": "short", "text": "x"}),
                      content_type="application/json")
    assert bad.status_code == 400
    # telegram kanali klinikasiz ishlamaydi
    tg = client.post("/api/chat", json.dumps({"clinic": "", "channel": "telegram", "user_id": "123", "text": "x"}),
                     content_type="application/json")
    assert tg.status_code == 404


def test_landing_has_both_products(client, db):
    page = client.get("/").content.decode()
    assert 'id="kotib"' in page and 'id="bemor"' in page and 'id="klinika"' in page
    assert "Qabul AI" in page and "AI-kotib" in page and 'href="/ai/"' in page and "103" in page


def test_home_is_chat_only(client, net):
    page = client.get("/ai/").content.decode()
    assert "Qabul AI yordamchisiman" in page and 'id="aiLoc"' in page and "var FIXED = null" in page
    assert 'class="hello"' not in page and "Qayeringiz" not in page   # faqat chat, qo'shimcha blok yo'q
    assert "Chilonzor klinikasi" not in page  # klinikalar ro'yxati sahifada yo'q, faqat chat


@pytest.mark.parametrize("raw,expected", [
    ("41.2995, 69.2401", (41.2995, 69.2401)),
    ("https://www.google.com/maps/place/X/@41.3111,69.2797,17z/data=!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d41.3112!4d69.2798",
     (41.3112, 69.2798)),
    ("https://www.google.com/maps/@41.3111,69.2797,15z", (41.3111, 69.2797)),
    ("https://yandex.uz/maps/?ll=69.240100%2C41.299500&z=16", (41.2995, 69.2401)),
    ("Chilonzor", None),
])
def test_parse_location(raw, expected):
    got = parse_location(raw)
    if expected is None:
        assert got is None
    else:
        assert got == pytest.approx(expected)


def test_superpanel_saves_location(client, db):
    from django.contrib.auth.models import User
    admin = User.objects.create_superuser("boss", password="x-test-pass-123")
    client.force_login(admin)
    c = Clinic.objects.create(name="K", slug="k")
    r = client.post(f"/super/clinics/{c.id}/", {"name": "K", "slug": "k", "district": "Chilonzor tumani",
                                                      "location": "41.2756, 69.2040", "active": "on"})
    assert r.status_code in (200, 302)
    c.refresh_from_db()
    assert (c.latitude, c.longitude) == pytest.approx((41.2756, 69.2040)) and c.district == "Chilonzor tumani"
    r = client.post(f"/super/clinics/{c.id}/", {"name": "K", "slug": "k", "location": "69.2040, 41.2756",
                                                      "active": "on"})
    assert "O&#x27;zbekistondan tashqarida" in r.content.decode() or "tashqarida" in r.content.decode()


# --- Biz bilan ishlamaydigan shifoxonalar: faqat ma'lumot ---

def other(name, lat, lng, services="", district="", active=True):
    from core.models import OtherHospital
    return OtherHospital.objects.create(name=name, services=services, district=district, address=f"{name} manzili",
                                        phone="+998 71 111 11 11", latitude=lat, longitude=lng, active=active)


def find(net, place, **kw):
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("ok")

    llm = FakeLLM([call("find_nearest_clinics", place=place, **kw), after_tool])
    run_router(llm, place)
    return seen["r"], llm


def test_other_hospitals_listed_after_partners(net):
    other("Yaqin poliklinika", 41.3450, 69.2850, "Terapevt, Pediatr")
    other("Yaqin stomatologiya", 41.3440, 69.2830, "Tish shifokori")
    other("Uzoq shifoxona", 40.3864, 71.7843)          # Farg'ona — radiusdan tashqarida
    other("Yashirin shifoxona", 41.3445, 69.2840, active=False)
    r, llm = find(net, "Yunusobod", specialty="Tish shifokori")
    assert r["clinics"][0]["slug"] == "yunusobod" and r["clinics"][0]["online_booking"] is True
    names = [o["name"] for o in r["other_hospitals"]]
    assert names[0] == "Yaqin stomatologiya"            # kerakli yo'nalish birinchi
    assert "Uzoq shifoxona" not in names and "Yashirin shifoxona" not in names
    assert all(o["online_booking"] is False and "slug" not in o for o in r["other_hospitals"])
    assert len(names) <= router.MAX_OTHERS and "display_note" in r
    # hamkor bo'lmaganlar umumiy promptdagi klinikalar ro'yxatiga kirmaydi (ularni select_clinic qilib bo'lmaydi)
    assert "Yaqin poliklinika" not in llm.requests[0]["prompt"]


def test_other_hospitals_shown_even_without_partners(db):
    other("Sergeli poliklinikasi", 41.2270, 69.2190)
    r, _ = find(None, "Sergeli")
    assert r["clinics"] == [] and r["other_hospitals"][0]["name"] == "Sergeli poliklinikasi"
    assert r["other_hospitals"][0]["services"] == ["umumiy"]


def test_other_hospital_without_coords_only_by_district_name(net):
    other("Joysiz shifoxona", None, None, district="Uchtepa tumani")
    r, _ = find(net, "Qatortol")                       # joy topilmadi va so'z mos emas
    assert r["other_hospitals"] == []
    r, _ = find(net, "Uchtepa mahallasi", lat=55.0, lng=37.0)   # Uchtepa — kodda bor, masofa bor -> joysiz chiqmaydi
    assert all(o["name"] != "Joysiz shifoxona" for o in r["other_hospitals"])


def test_cannot_select_other_hospital(net):
    other("Begona shifoxona", 41.3445, 69.2840)
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("Unga onlayn yozib bo'lmaydi")

    llm = FakeLLM([call("select_clinic", slug="begona-shifoxona"), after_tool])
    out = run_router(llm, "begona shifoxonaga yozing")
    assert seen["r"]["error"] == "clinic_not_found" and "clinic" not in out


def test_superpanel_other_hospitals_crud(client, db):
    from django.contrib.auth.models import User
    from core.models import OtherHospital
    client.force_login(User.objects.create_superuser("boss2", password="x-test-pass-123"))
    assert "Boshqa shifoxonalar" in client.get("/super/others/").content.decode()
    r = client.post("/super/others/new/", {"name": "Poliklinika 5", "services": "Terapevt", "district": "Chilonzor",
                                           "location": "https://www.google.com/maps/@41.2756,69.2040,16z", "active": "on"})
    assert r.status_code == 302
    h = OtherHospital.objects.get()
    assert (h.latitude, h.longitude) == pytest.approx((41.2756, 69.2040)) and h.active
    client.post(f"/super/others/{h.id}/", {"name": "Poliklinika 5", "location": ""})
    h.refresh_from_db()
    assert not h.active and h.latitude is None
    client.post(f"/super/others/{h.id}/delete/")
    assert not OtherHospital.objects.exists()


def test_clinic_staff_cannot_open_others(client, net):
    from django.contrib.auth.models import User
    from core.models import ClinicStaff
    u = User.objects.create_user("staff_x", password="x-test-pass-123")
    ClinicStaff.objects.create(user=u, clinic=net["chilonzor"])
    client.force_login(u)
    assert client.get("/super/others/").status_code == 302


def test_search_is_forced_when_model_only_promises(net):
    """Model "qidirib ko'raman" deb tool chaqirmasa, kod find_nearest_clinics ni majburlaydi."""
    llm = FakeLLM([
        text("Bodomzor atrofidan qidirib ko'raman."),              # va'da, tool yo'q
        call("find_nearest_clinics", place="Bodomzor metrosi"),   # majburlangan chaqiruv
        text("Eng yaqini Yunusobod klinikasi."),
    ])
    out = run_router(llm, "Tishim og'riyapti, Bodomzor metrosi yonida turaman")
    assert llm.requests[1]["force"] == "find_nearest_clinics" and out["options"]


def test_no_forcing_without_place(net):
    llm = FakeLLM([text("Qayerda yashaysiz?")])
    out = run_router(llm, "Tishim og'riyapti")
    assert out["reply"] == "Qayerda yashaysiz?" and len(llm.requests) == 1


def test_single_listing_recommended_first_and_fixed_closing(net):
    """Hamma bir xil ro'yxatda: 1-o'rinda tavsiya etilgan hamkor, qolganlari masofa bo'yicha; yakuniy gap doimiy."""
    other("Sergeli poliklinikasi", 41.2280, 69.2200)            # eng yaqin, lekin hamkor emas
    llm = FakeLLM([call("find_nearest_clinics", place="Sergeli", specialty="Terapevt"),
                   text("Tezroq sog'ayib keting! Yaqin atrofdagi shifoxonalar:")])
    out = run_router(llm, "Boshim og'riyapti, Sergelida turaman")
    opts = out["options"]
    assert opts[0]["name"] == "Sergeli klinikasi" and opts[0]["recommended"] and opts[0]["partner"]
    assert [o["n"] for o in opts] == list(range(1, len(opts) + 1))
    assert sum(o["recommended"] for o in opts) == 1                      # faqat bittasi ajralib turadi
    rest = [o for o in opts[1:] if o.get("distance_text")]
    assert opts[1]["name"] == "Sergeli poliklinikasi" and not opts[1]["partner"]   # qolganlari masofa bo'yicha
    assert set(opts[0]) == set(opts[1])                                   # bir xil format
    assert "slug" not in opts[0] and "Tezroq sog'ayib keting!" in out["reply"]
    assert out["closing"] == router.CLOSING_PARTNER and "bo'sh vaqtlarini tekshirib" in out["closing"]
    saved = Conversation.objects.get(clinic=None).messages.filter(role="model").last().content["parts"][0]["text"]
    assert "1. Sergeli klinikasi (tavsiya" in saved and "biz bilan ishlamaydi" in saved and router.CLOSING_PARTNER in saved


def test_model_listing_replaced_by_code_listing(net):
    """Model o'zi klinikalarni sanasa — uning matni o'rniga standart kirish gapi (takror bo'lmasin)."""
    llm = FakeLLM([call("find_nearest_clinics", place="Sergeli"),
                   text("1. Sergeli klinikasi — juda yaqin. 2. Chilonzor klinikasi. Qaysi biri?")])
    out = run_router(llm, "Sergelida turaman")
    assert out["reply"] == router.DEFAULT_INTRO and out["options"]


def test_no_partner_nearby_closing(db):
    other("Sergeli poliklinikasi", 41.2280, 69.2200)
    llm = FakeLLM([call("find_nearest_clinics", place="Sergeli"), text("Yaqin atrofdagi shifoxonalar:")])
    out = run_router(llm, "Sergelida turaman")
    assert out["options"][0]["partner"] is False and not out["options"][0]["recommended"]
    assert out["closing"] == router.CLOSING_NO_PARTNER


def test_listing_limits_far_items_and_size(net):
    for i in range(5):
        other(f"Yaqin poliklinika {i}", 41.3450 + i * 0.001, 69.2850)
    other("Uzoq poliklinika", 41.4400, 69.2850)   # ~10,5 km
    llm = FakeLLM([call("find_nearest_clinics", place="Yunusobod"), text("Yaqin shifoxonalar:")])
    out = run_router(llm, "Yunusobodda turaman")
    names = [o["name"] for o in out["options"]]
    assert len(names) <= router.MAX_LISTING and names[0] == "Yunusobod klinikasi"
    assert sum(not o["partner"] for o in out["options"]) == router.MAX_OTHERS
    assert "Uzoq poliklinika" not in names and "Sergeli klinikasi" not in names   # Sergeli ~13 km


def test_far_specialty_clinic_does_not_beat_local_clinic(db):
    """Samarqanddagi bemor: tish shifokori faqat 130 km naridagi Qarshida — tavsiya o'z shahridagi klinika."""
    make_clinic("samarqand", "Samarqand klinikasi", 39.6542, 66.9597, ("Terapevt", "Pediatr"))
    make_clinic("qarshi", "Qarshi klinikasi", 38.8606, 65.7891, ("Terapevt", "Tish shifokori"))
    seen = {}

    def after_tool(contents):
        seen["r"] = tool_result(contents)
        return text("Yaqin klinika.")

    llm = FakeLLM([call("find_nearest_clinics", place="Samarqand", specialty="Tish shifokori"), after_tool])
    out = run_router(llm, "Samarqandda turaman, tishim og'riyapti")
    assert seen["r"]["clinics"][0]["slug"] == "samarqand"
    assert out["options"][0]["name"] == "Samarqand klinikasi" and out["options"][0]["recommended"]
    assert all(o["name"] != "Qarshi klinikasi" for o in out["options"])   # 10 km dan uzoq — ro'yxatda yo'q
