"""Tutun testi: loyihadagi BARCHA sahifalar (URL ro'yxatidan avtomatik) har bir rol bilan ochiladi — 500 xato bo'lmasin.

Rollar: mehmon, platforma egasi (superuser), klinika admini, shifokor. Yangi sahifa qo'shilsa, test uni o'zi qamraydi.
"""
import datetime as dt
import re

import pytest
from django.contrib.auth.models import User
from django.urls import URLPattern, URLResolver, get_resolver
from django.utils import timezone

from core.models import ClinicStaff, OtherHospital, Slot, VisitNote
from core.tests.test_scribe import make

SKIP_PREFIXES = ("django-admin/",)   # Django'ning o'z admini — alohida, uni Django sinaydi


def iter_patterns(resolver=None, prefix=""):
    for p in (resolver or get_resolver()).url_patterns:
        route = prefix + str(p.pattern)
        if isinstance(p, URLResolver):
            if not route.startswith(SKIP_PREFIXES):
                yield from iter_patterns(p, route)
        elif isinstance(p, URLPattern):
            yield route


def fill(route, ids):
    """'panel/doctors/<int:pk>/edit/' -> '/panel/doctors/5/edit/' (haqiqiy obyekt id lari bilan)."""
    def sub(m):
        conv, name = m.group(1), m.group(2)
        if conv == "slug" or name == "slug":
            return ids["slug"]
        if conv == "path":
            return "x"
        key = next((k for k in ("staff_id", "booking_pk") if k == name), None)
        if key:
            return str(ids[key])
        return str(ids.get(route_kind(route), ids["doctor"]))
    url = "/" + re.sub(r"<(?:(\w+):)?(\w+)>", sub, route)
    return url.replace("^", "").replace("$", "")


def route_kind(route):
    for word, key in (("notes/", "note"), ("slots/", "slot"), ("bookings/", "booking"), ("specialties/", "specialty"),
                      ("others/", "other"), ("super/clinics/", "clinic"), ("doctors/", "doctor")):
        if word in route:
            return key
    return "doctor"


@pytest.fixture
def world(db):
    clinic, booking = make("smoke")
    doc = booking.slot.doctor
    note = VisitNote.objects.create(booking=booking, complaint="test", vitals={"bp": "120/80"},
                                    medications=[{"name": "Dori", "dose": "1", "how": "", "duration": ""}])
    other = OtherHospital.objects.create(name="Boshqa", latitude=41.3, longitude=69.2)
    admin = User.objects.create_user("smoke_admin", password="x-test-pass-123")
    staff_admin = ClinicStaff.objects.create(user=admin, clinic=clinic)
    du = User.objects.create_user("smoke_doc", password="x-test-pass-123")
    ClinicStaff.objects.create(user=du, clinic=clinic, role=ClinicStaff.DOCTOR, doctor=doc)
    owner = User.objects.create_superuser("smoke_owner", password="x-test-pass-123")
    ids = {"slug": clinic.slug, "doctor": doc.id, "booking": booking.id, "booking_pk": booking.id, "note": note.id,
           "slot": Slot.objects.filter(doctor=doc).first().id, "specialty": doc.specialty_id, "other": other.id,
           "clinic": clinic.id, "staff_id": staff_admin.id}
    return {"ids": ids, "users": {"mehmon": None, "egasi": owner, "admin": admin, "shifokor": du}, "clinic": clinic}


@pytest.mark.parametrize("role", ["mehmon", "egasi", "admin", "shifokor"])
def test_no_page_returns_500(client, world, role):
    user = world["users"][role]
    if user:
        client.force_login(user)
    if role == "egasi":  # platforma egasi klinika paneliga "kiradi"
        client.post(f"/super/clinics/{world['clinic'].id}/enter/")
    failures, routes = [], list(iter_patterns())
    assert len(routes) >= 40  # ro'yxat haqiqatan yig'ildi
    for route in routes:
        url = fill(route, world["ids"])
        try:
            r = client.get(url)
        except Exception as e:  # noqa: BLE001 — har qanday istisno ham xato
            failures.append(f"{url}: {type(e).__name__}: {e}"[:300])
            continue
        if r.status_code >= 500:
            failures.append(f"{url}: {r.status_code}")
    assert not failures, f"{role}:\n" + "\n".join(failures)
