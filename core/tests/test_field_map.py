"""Desktop: AI-kotib yozuvi -> forma maydonlari (qoida + AI zaxira)."""
from core.services import field_map
from core.services.field_map import build_plan, note_values, rule_match

LABELS = ["Familiya, ism, otasining ismi", "Дата рождения", "Jinsi", "ПИНФЛ", "Pasport seriyasi va raqami",
          "Yashash manzili", "Murojaat sababi", "Жалобы", "Anamnez morbi", "Объективный осмотр",
          "АД (mm sim. ust.)", "Ps", "T°", "Vazn, kg", "Asosiy tashxis", "МКБ-10", "Назначения (dori vositalari)",
          "Tahlil va tekshiruvlarga yo'llanma", "Tavsiyalar", "Qayta ko'rik sanasi"]
EXPECTED = ["patient_full_name", "patient_birth", "patient_gender", "patient_pinfl", "patient_passport",
            "patient_address", "reason", "complaint", "history", "examination", "bp", "pulse", "temp", "weight",
            "diagnosis", "icd10", "medications", "tests_ordered", "plan", "next_visit"]
NOTE = {"patient_full_name": "Karimov Aziz", "patient_gender": "erkak", "patient_pinfl": "31503800123456",
        "complaint": "Bosh og'riydi. Kechqurun kuchayadi.", "examination": "Bosim 160/100",
        "vitals": {"bp": "160/100 mm sim.ust.", "pulse": ""}, "diagnosis": "Gipertoniya (taxmin)", "icd10": "I10",
        "medications": [{"name": "Lizinopril", "dose": "10 mg", "how": "kuniga 1 mahal", "duration": "30 kun"},
                        {"name": "Aspirin", "dose": "75 mg", "how": "", "duration": ""}],
        "tests_ordered": "- UQT\n- EKG", "next_visit": "1 haftadan keyin"}


def fields(labels, kind="text"):
    return [{"index": i + 1, "key": f"k{i + 1}", "label": lbl, "kind": kind} for i, lbl in enumerate(labels)]


def test_rules_map_mixed_language_form():
    got = rule_match(fields(LABELS))
    assert [got.get(i + 1) for i in range(len(LABELS))] == EXPECTED


def test_specific_beats_generic_and_one_source_per_field():
    # "Qayta ko'rik" — keyingi qabul (ko'rik emas); ikkita "Tashxis" maydoni — faqat bittasiga
    got = rule_match(fields(["Ko'rik", "Qayta ko'rik sanasi", "Tashxis", "Tashxis (yo'ldosh)", "Адрес"]))
    assert got[1] == "examination" and got[2] == "next_visit" and got[5] == "patient_address"
    assert list(got.values()).count("diagnosis") == 1
    assert rule_match(fields(["Ўзбекча: Шикоят", "Ташхис"])) == {1: "complaint", 2: "diagnosis"}


def test_plan_values_and_formats():
    fs = fields(["Jinsi", "Жалобы", "Murojaat sababi", "Назначения", "Анализы", "Ps", "Shifokor imzosi"])
    fs[0]["kind"] = "select"
    fs[0]["options"] = ["", "Erkak", "Ayol"]
    fs[3]["kind"] = "multiline"
    fs[4]["kind"] = "text"   # bir qatorli maydonga ko'p qatorli matn — bir qatorga
    plan = {p["label"]: p for p in build_plan(fs, NOTE)}
    assert plan["Jinsi"]["value"] == "Erkak"
    assert plan["Murojaat sababi"]["value"] == "Bosh og'riydi."
    assert plan["Назначения"]["value"] == "Lizinopril 10 mg kuniga 1 mahal 30 kun\nAspirin 75 mg"
    assert plan["Анализы"]["value"] == "UQT; EKG"
    assert plan["Ps"]["source"] == "pulse" and plan["Ps"]["value"] == ""      # aytilmagan — bo'sh
    assert plan["Shifokor imzosi"]["source"] == "" and plan["Shifokor imzosi"]["by"] == ""


def test_ai_only_for_unmatched_and_gets_no_patient_values(monkeypatch):
    seen = {}

    def fake_ai(rest, llm, exclude_keys=()):
        seen["labels"] = [f["label"] for f in rest]
        seen["payload"] = repr(rest)
        return {f["index"]: "examination" for f in rest if f["label"] == "Status localis"}
    monkeypatch.setattr(field_map, "ai_match", fake_ai)
    plan = build_plan(fields(["Жалобы", "Status localis", "Ish joyi"]), NOTE, llm=object())
    assert seen["labels"] == ["Status localis", "Ish joyi"]
    assert "Karimov" not in seen["payload"] and "3150" not in seen["payload"]
    by = {p["label"]: p for p in plan}
    assert by["Status localis"]["by"] == "AI" and by["Status localis"]["value"] == "Bosim 160/100"
    assert by["Жалобы"]["by"] == "qoida" and by["Ish joyi"]["source"] == ""


def test_note_values_skips_empty():
    v = note_values(NOTE)
    assert "history" not in v and "pulse" not in v and v["bp"].startswith("160/100")


def test_word_start_and_visit_date_and_reason_select():
    fs = fields(["* Sana", "* Ariza sababi", "* XKT (MKB-10 bo'yicha qidirish)", "Адрес", "АД"])
    fs[1]["kind"] = "select"
    fs[1]["options"] = ["", "Profilaktik ko'rik", "Kasallik", "Dispanser nazorat"]
    got = rule_match(fs)
    assert got == {1: "visit_date", 2: "reason", 3: "icd10", 4: "patient_address", 5: "bp"}  # bo'y/ад emas
    plan = {p["index"]: p["value"] for p in build_plan(fs, {**NOTE, "visit_date": "12.12.2026"})}
    assert plan[1] == "12.12.2026" and plan[2] == "Kasallik" and plan[3] == "I10"
