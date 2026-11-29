"""import_osm_hospitals: har hududdan N tadan, eng ma'lumotlilari, takrorsiz; faqat 'Boshqa shifoxonalar' ga."""
import json

from django.core.management import call_command

from core.models import Clinic, OtherHospital


def el(name, lat, lon, **tags):
    return {"type": "node", "lat": lat, "lon": lon, "tags": {"name": name, **tags}}


def test_import_picks_best_and_skips_duplicates(tmp_path, db):
    data = {"UZ-SA": {"region": "Samarqand viloyati", "items": [
        el("Samarqand viloyat ko'p tarmoqli tibbiyot markazi", 39.65, 66.96, phone="+998 66 233 00 00",
           **{"addr:city": "Samarqand", "addr:street": "Amir Temur", "addr:housenumber": "1"}),
        el("Shahar 1-shifoxonasi", 39.66, 66.95, **{"addr:city": "Samarqand"}),
        el("Больница", 39.67, 66.94),                       # umumiy nom — tashlanadi
        el("Shahar 1-shifoxonasi", 39.661, 66.951),          # takror nom — tashlanadi
        {"type": "way", "center": {"lat": 39.7, "lon": 66.9}, "tags": {"name": "Tuman tibbiyot birlashmasi"}},
    ]}, "UZ-XO": {"region": "Xorazm viloyati", "items": [el("Urganch shahar shifoxonasi", 41.55, 60.63)]}}
    p = tmp_path / "osm.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    call_command("import_osm_hospitals", str(p), per_region=2)
    names = list(OtherHospital.objects.order_by("id").values_list("name", flat=True))
    assert names[0] == "Samarqand viloyat ko'p tarmoqli tibbiyot markazi"      # telefon+manzil birinchi
    assert len([n for n in names if "Samarqand" in n or "Shahar" in n or "Tuman" in n]) == 2   # per_region=2
    assert "Urganch shahar shifoxonasi" in names and "Больница" not in names
    h = OtherHospital.objects.get(name__startswith="Samarqand viloyat")
    assert h.phone == "+998 66 233 00 00" and h.address == "Samarqand, Amir Temur 1"
    assert h.district == "Samarqand viloyati" and h.kind.endswith("OpenStreetMap") and h.latitude == 39.65
    assert not Clinic.objects.exists()                                       # hamkor klinika yaratilmaydi

    call_command("import_osm_hospitals", str(p), per_region=2)              # qayta — takror yo'q
    assert OtherHospital.objects.count() == len(names)


def test_dry_run_writes_nothing(tmp_path, db):
    p = tmp_path / "osm.json"
    p.write_text(json.dumps({"UZ-SA": {"region": "S", "items": [el("Test shifoxonasi", 39.6, 66.9)]}}), encoding="utf-8")
    call_command("import_osm_hospitals", str(p), dry_run=True)
    assert not OtherHospital.objects.exists()


def test_seed_regions_demo(db):
    from core.models import Doctor
    from core.services.router import public_clinics
    call_command("seed_regions_demo")
    call_command("seed_regions_demo")                                  # qayta — takror yo'q
    demo = Clinic.objects.filter(slug__startswith="demo-")
    assert demo.count() == 13 and all("(demo)" in c.name for c in demo)
    for c in demo:
        assert Doctor.objects.filter(specialty__clinic=c).count() == 3
    assert {c.slug for c in public_clinics()} >= {"demo-samarqand", "demo-nukus"}   # saytda hamkor sifatida ko'rinadi


def test_non_patient_facilities_excluded(tmp_path, db):
    p = tmp_path / "osm.json"
    p.write_text(json.dumps({"UZ-QR": {"region": "Q", "items": [
        el("Nókis qalası sanitar-epidemlogiya bólimi", 42.46, 59.61),
        el("Respublika sil sanatoriyasi", 42.47, 59.62),
        el("Nukus shahar bolalar shifoxonasi", 42.45, 59.60)]}}), encoding="utf-8")
    call_command("import_osm_hospitals", str(p))
    assert list(OtherHospital.objects.values_list("name", flat=True)) == ["Nukus shahar bolalar shifoxonasi"]
