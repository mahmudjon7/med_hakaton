"""Sinov stendi: gipotezani shifokor-mentor bilan tekshirish (5 ta qabul, qo'lda vs SI yozuvini tekshirish)."""
import csv
import json

from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.models import SinovNatija
from core.services.sinov import BY_ID, SCENARIOS, compare_meds, scenario_text

from .views import _process, clinic_required


def _rows(request):
    """Ssenariy bo'yicha jadval: har birida oxirgi qo'lda va oxirgi SI natijasi."""
    last = {}
    for r in SinovNatija.objects.filter(clinic=request.clinic).order_by("created_at"):
        last[(r.scenario, r.mode)] = r
    rows, a_sum, b_sum, n, dose_total = [], 0.0, 0.0, 0, 0
    for s in SCENARIOS:
        a, b = last.get((s["id"], SinovNatija.QOLDA)), last.get((s["id"], SinovNatija.SI))
        saved = round(100 * (1 - b.seconds / a.seconds)) if a and b and a.seconds else None
        if a and b:
            a_sum += a.seconds
            b_sum += b.seconds
            n += 1
        dose_total += b.dose_errors if b else 0
        rows.append({"s": s, "a": a, "b": b, "saved": saved})
    avg_saved = round(100 * (1 - b_sum / a_sum)) if n and a_sum else None
    return {
        "rows": rows, "done": n, "avg_a": a_sum / n if n else None, "avg_b": b_sum / n if n else None,
        "avg_saved": avg_saved, "dose_total": dose_total,
        "confirmed": None if n < len(SCENARIOS) else (avg_saved is not None and avg_saved >= 50 and dose_total == 0),
    }


@clinic_required
def sinov(request):
    try:
        current = BY_ID[int(request.GET.get("s", 1))]
    except (KeyError, ValueError):
        current = SCENARIOS[0]
    return render(request, "panel/sinov.html", {
        "scenarios": SCENARIOS, "current": current, "script": scenario_text(current), **_rows(request),
    })


@clinic_required
@require_POST
def sinov_process(request):
    """SI rejimi: audio yoki ssenariy matnidan yozuv (oddiy AI-kotib bilan bir xil, saqlanmaydi)."""
    return _process(request, None, request.doctor)


@clinic_required
@require_POST
def sinov_save(request):
    try:
        data = json.loads(request.body or b"{}")
        scenario = BY_ID[int(data.get("scenario"))]
        mode = data.get("mode")
        seconds = float(data.get("seconds"))
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "Noto'g'ri ma'lumot"}, status=400)
    if mode not in (SinovNatija.QOLDA, SinovNatija.SI) or not 1 <= seconds <= 3600:
        return JsonResponse({"error": "Noto'g'ri ma'lumot"}, status=400)
    errors, notes = compare_meds(scenario["meds"], data.get("medications"))
    ai_seconds = data.get("ai_seconds")
    r = SinovNatija.objects.create(
        clinic=request.clinic, user=request.user, scenario=scenario["id"], mode=mode, seconds=round(seconds, 1),
        ai_seconds=round(float(ai_seconds), 1) if isinstance(ai_seconds, (int, float)) else None,
        dose_errors=errors, details=notes,
    )
    return JsonResponse({"ok": True, "dose_errors": errors, "notes": notes, "seconds": r.seconds})


@clinic_required
@require_POST
def sinov_reset(request):
    SinovNatija.objects.filter(clinic=request.clinic).delete()
    return redirect("panel:sinov")


@clinic_required
def sinov_csv(request):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="gipoteza-sinovi.csv"'
    resp.write("﻿")
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Qabul", "Ssenariy", "Qo'lda, soniya", "SI tekshirish, soniya", "AI ishlashi, soniya",
                "Tejalgan, %", "Doza xatolari (SI)", "Doza xatolari (qo'lda)", "Izoh"])
    data = _rows(request)
    for row in data["rows"]:
        a, b = row["a"], row["b"]
        w.writerow([row["s"]["id"], row["s"]["title"], a.seconds if a else "", b.seconds if b else "",
                    b.ai_seconds if b and b.ai_seconds is not None else "",
                    row["saved"] if row["saved"] is not None else "", b.dose_errors if b else "",
                    a.dose_errors if a else "", "; ".join((b.details if b else []) or [])])
    w.writerow([])
    w.writerow(["O'rtacha", "", round(data["avg_a"], 1) if data["avg_a"] else "",
                round(data["avg_b"], 1) if data["avg_b"] else "", "",
                data["avg_saved"] if data["avg_saved"] is not None else "", data["dose_total"], "", ""])
    w.writerow(["Barcha yozuvlar (har bir urinish)"])
    w.writerow(["Ssenariy", "Usul", "Vaqt, soniya", "AI ishlashi, soniya", "Doza xatolari", "Vaqti", "Izoh"])
    for r in SinovNatija.objects.filter(clinic=request.clinic).order_by("created_at"):
        w.writerow([r.scenario, r.get_mode_display(), r.seconds, r.ai_seconds or "", r.dose_errors,
                    r.created_at.strftime("%d.%m.%Y %H:%M:%S"), "; ".join(r.details or [])])
    return resp
