"""Sinov stendi (gipoteza: qo'lda vs SI yozuvini tekshirish) va dozalarni suhbat bilan solishtirish."""
import json

from core.models import SinovNatija
from core.services.dose_check import ungrounded_doses, words_to_numbers
from core.services.sinov import SCENARIOS, compare_meds
from core.tests.test_bot_doctor import env  # noqa: F401  (fixture)
from core.tests.test_new_features import _doctor_login


def test_uzbek_number_words():
    assert words_to_numbers("Omeprazol yigirma milligramm, o'n to'rt kun") == [20, 14]
    assert words_to_numbers("bosim bir yuz yigirma ga sakson") == [120, 80]
    assert words_to_numbers("besh yuz mg") == [500]
    assert words_to_numbers("o‘ttiz sakkiz") == [38]                 # boshqa apostrof
    assert 500 in words_to_numbers("Metformin 500 mg")


def test_dose_must_be_said_in_conversation():
    said = "Shifokor: Amlodipin besh milligramm, kuniga bir marta."
    assert ungrounded_doses([{"name": "Amlodipin", "dose": "5 mg"}], said) == []
    bad = ungrounded_doses([{"name": "Amlodipin", "dose": "10 mg"}], said)
    assert bad and bad[0]["missing"] == [10]


def test_compare_meds_counts_dose_errors():
    exp = SCENARIOS[2]["meds"]                                         # amoksitsillin 500 + paratsetamol 500
    ok = [{"name": "Amoksitsillin", "dose": "500 mg"}, {"name": "paracetamol", "dose": "500mg"}]
    assert compare_meds(exp, ok) == (0, [])
    errors, notes = compare_meds(exp, [{"name": "Amoksitsilin", "dose": "250 mg"}])
    assert errors == 2 and any("250" in n for n in notes) and any("yozilmagan" in n for n in notes)
    errors, _ = compare_meds(exp, ok + [{"name": "Ibuprofen", "dose": "400 mg"}])
    assert errors == 1                                                 # ortiqcha dori ham xato


def test_sinov_page_save_and_verdict(client, env):  # noqa: F811
    _doctor_login(client, env["doc"])
    assert client.get("/panel/sinov/?s=2").status_code == 200
    for s in SCENARIOS:
        for mode, sec in (("qolda", 120), ("si", 40)):
            r = client.post("/panel/sinov/save/", json.dumps({"scenario": s["id"], "mode": mode, "seconds": sec,
                                                             "medications": s["meds"], "ai_seconds": 6.5}),
                            content_type="application/json")
            assert r.status_code == 200 and r.json()["dose_errors"] == 0
    page = client.get("/panel/sinov/").content.decode()
    assert "67%" in page and "Gipoteza tasdiqlandi" in page
    csv_text = client.get("/panel/sinov/natijalar.csv").content.decode("utf-8-sig")
    assert "Tejalgan" in csv_text and "67" in csv_text
    assert client.post("/panel/sinov/save/", json.dumps({"scenario": 9, "mode": "si", "seconds": 5}),
                       content_type="application/json").status_code == 400
    client.post("/panel/sinov/reset/")
    assert not SinovNatija.objects.exists()


def test_sinov_results_are_per_clinic(client, env):  # noqa: F811
    SinovNatija.objects.create(clinic=env["cb"], scenario=1, mode="qolda", seconds=99)
    _doctor_login(client, env["doc"])
    assert "99 s" not in client.get("/panel/sinov/").content.decode()


def test_new_note_without_booking_and_test_card(client, env):  # noqa: F811
    """Telefonda qabulsiz yangi yozuv: sahifa, bo'sh saqlash rad etiladi, to'ldirilgani shifokor nomidan saqlanadi."""
    from core.models import VisitNote
    assert client.get("/test-karta/").status_code == 200  # hakamlar sahifasi ochiq
    assert client.get("/panel/notes/new/").status_code == 302  # kirmagan — login
    _doctor_login(client, env["doc"])
    page = client.get("/panel/notes/new/").content.decode()
    assert "Yangi yozuv" in page and "/panel/notes/new/save/" in page
    before = VisitNote.objects.count()
    assert client.post("/panel/notes/new/save/", {"action": "draft"}).status_code == 302
    assert VisitNote.objects.count() == before  # bo'sh yozuv saqlanmaydi
    r = client.post("/panel/notes/new/save/", {"action": "final", "complaint": "Bosh og'riq",
                                               "diagnosis": "Gipertenziya", "patient_full_name": "Aliyev Vali"})
    note = VisitNote.objects.latest("pk")
    assert r.status_code == 302 and r["Location"] == f"/panel/notes/{note.pk}/"
    assert note.doctor == env["doc"] and note.booking_id is None and note.status == VisitNote.FINAL
