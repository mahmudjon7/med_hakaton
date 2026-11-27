import datetime as dt

from core.models import Slot
from core.services.tools import TOOL_DECLARATIONS, TOOLS, dispatch
from core.tests.conftest import MONDAY

TUESDAY = (MONDAY + dt.timedelta(days=1)).isoformat()


def ctx(now):
    return {"channel": "web", "now": now}


def test_declarations_match_implementations():
    assert {d["name"] for d in TOOL_DECLARATIONS} == set(TOOLS)


def test_list_specialties(clinic, now):
    names = [s["name"] for s in dispatch("list_specialties", {}, ctx(now))["specialties"]]
    assert names == ["Kardiolog", "Terapevt"]


def test_required_docs(clinic, now):
    r = dispatch("get_required_docs", {"specialty_id": clinic["kar"].id}, ctx(now))
    assert r == {"specialty": "Kardiolog", "docs": "- Pasport\n- EKG"}


def test_find_free_slots_many_free(clinic, now):
    r = dispatch("find_free_slots", {"specialty_id": clinic["ter"].id, "date": TUESDAY}, ctx(now))
    assert r["day_status"] == "many_free" and r["free_count"] == 14 and r["weekday"] == "seshanba"


def test_find_free_slots_requested_time_busy(clinic, now):
    Slot.objects.filter(doctor=clinic["d1"], date=TUESDAY, start_time=dt.time(11, 0)).update(status="booked")
    r = dispatch("find_free_slots",
                 {"specialty_id": clinic["ter"].id, "date": TUESDAY, "time": "11:00"}, ctx(now))
    assert r["requested_time"]["free"] is False
    assert {s["time"] for s in r["requested_time"]["nearest"][:2]} == {"10:30", "11:30"}


def test_find_free_slots_requested_time_free(clinic, now):
    r = dispatch("find_free_slots",
                 {"specialty_id": clinic["ter"].id, "date": TUESDAY, "time": "15:00"}, ctx(now))
    assert r["requested_time"]["free"] is True and r["requested_time"]["slot"]["time"] == "15:00"


def test_find_free_slots_full_day_suggests_next(clinic, now):
    Slot.objects.filter(doctor=clinic["d1"], date=TUESDAY).update(status="booked")
    r = dispatch("find_free_slots", {"specialty_id": clinic["ter"].id, "date": TUESDAY}, ctx(now))
    assert r["day_status"] == "full"
    assert r["next_free_days"][0]["date"] == (MONDAY + dt.timedelta(days=2)).isoformat()


def test_find_free_slots_past_and_sunday(clinic, now):
    past = dispatch("find_free_slots", {"specialty_id": clinic["ter"].id, "date": "2026-12-01"}, ctx(now))
    assert past["day_status"] == "past"
    sun = dispatch("find_free_slots", {"specialty_id": clinic["ter"].id, "date": "2026-12-13"}, ctx(now))
    assert sun["day_status"] == "not_working_day"


def test_book_slot_via_tool_uses_context_channel(clinic, now):
    slot = Slot.objects.get(doctor=clinic["d1"], date=TUESDAY, start_time=dt.time(9, 0))
    r = dispatch("book_slot", {"slot_id": slot.id, "patient_name": "Test", "phone": "901234567"},
                 {"channel": "telegram", "now": now})
    assert r["ok"] and r["address"] and "Pasport" in r["docs"]
    assert slot.bookings.get().channel == "telegram"


def test_bad_arguments_do_not_crash(clinic, now):
    c = ctx(now)
    cases = [
        ("get_required_docs", {}),
        ("get_required_docs", {"specialty_id": "abc"}),
        ("get_required_docs", {"specialty_id": 99999}),
        ("find_free_slots", {"specialty_id": clinic["ter"].id, "date": "ertaga"}),
        ("find_free_slots", {"specialty_id": clinic["ter"].id, "date": TUESDAY, "time": "kechqurun"}),
        ("find_free_slots", {"specialty_id": clinic["ter"].id, "date": TUESDAY, "doctor_id": clinic["d2"].id}),
        ("find_next_free_days", {"specialty_id": clinic["ter"].id, "from_date": TUESDAY, "limit": 500}),
        ("book_slot", {"slot_id": -1, "patient_name": "x", "phone": "901234567"}),
        ("book_slot", {"slot_id": 1, "patient_name": "", "phone": "901234567"}),
        ("cancel_booking", {}),
    ]
    for name, args in cases:
        r = dispatch(name, args, c)
        assert r.get("error") == "invalid_arguments", (name, args, r)
        assert r["message"]


def test_unknown_tool_and_non_dict_args(clinic, now):
    assert dispatch("drop_database", {}, ctx(now))["error"] == "unknown_tool"
    assert dispatch("list_specialties", ["x"], ctx(now))["error"] == "invalid_arguments"


def test_string_and_float_ids_are_accepted(clinic, now):
    r = dispatch("get_required_docs", {"specialty_id": float(clinic["ter"].id)}, ctx(now))
    assert r["specialty"] == "Terapevt"
    r = dispatch("get_required_docs", {"specialty_id": str(clinic["ter"].id)}, ctx(now))
    assert r["specialty"] == "Terapevt"
