import csv

from django.http import HttpResponse
from django.utils import timezone


def bookings_csv_response(queryset, filename_prefix="qabullar"):
    """Qabullar CSV (UTF-8 BOM — Excel o'zbekcha harflarni to'g'ri ochadi)."""
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename_prefix}_{stamp}.csv"'
    response.write("﻿")
    writer = csv.writer(response)
    writer.writerow(["ID", "Sana", "Soat", "Davomiyligi (daq)", "Shifokor", "Mutaxassislik",
                     "Bemor", "Telefon", "Kanal", "Holat", "Yaratilgan"])
    for b in queryset.select_related("slot__doctor__specialty").order_by("slot__date", "slot__start_time"):
        writer.writerow([
            b.id,
            b.slot.date.isoformat(),
            b.slot.start_time.strftime("%H:%M"),
            b.slot.duration_minutes,
            b.slot.doctor.full_name,
            b.slot.doctor.specialty.name,
            b.patient_name,
            b.phone,
            b.get_channel_display(),
            b.get_status_display(),
            timezone.localtime(b.created_at).strftime("%Y-%m-%d %H:%M"),
        ])
    return response


def notes_xlsx_response(queryset, filename_prefix="tibbiy_yozuvlar", report=None):
    """Tibbiy yozuvlar (AI-kotib) — haqiqiy Excel .xlsx: har yozuv bitta qator.

    DMED/MIS integratsiyasi yo'q: bu fayl qo'lda ko'chirish yoki import uchun.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    from core.models import VisitNote

    def style(ws, widths):
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="2563EB")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            row[2].number_format = "DD.MM.YYYY"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    def med_line(m):
        return " — ".join(x for x in [m.get("name"), m.get("dose"), m.get("how"), m.get("duration")] if x)

    wb = Workbook()
    ws = wb.active
    ws.title = "Yozuvlar"
    # 2-varaq: har dori alohida qator (qaysi dori qancha tayinlanganini filtrlash/hisoblash uchun)
    wm = wb.create_sheet("Dorilar")
    head = (["Yozuv ID", "Qabul ID", "Sana", "Soat", "Shifokor", "Mutaxassislik", "Bemor", "Telefon"]
            + [label for _, label in VisitNote.PATIENT_FIELDS[1:]]
            + [label for _, label in VisitNote.FIELDS[:3]]          # shikoyat, anamnez, ko'rik
            + [label for _, label in VisitNote.VITALS]              # har ko'rsatkich — alohida ustun
            + [VisitNote.FIELDS[3][1], "MKB-10"]                    # tashxis + kod
            + [VisitNote.FIELDS[4][1], "Dorilar", "Tahlil va tekshiruvlar", "Allergiya", VisitNote.FIELDS[5][1]]
            + ["Holat", "Tasdiqlangan", "O'zgartirilgan"])
    ws.append(head)
    wm.append(["Yozuv ID", "Qabul ID", "Sana", "Shifokor", "Bemor"] + [label for _, label in VisitNote.MED_KEYS]
              + ["Tashxis", "MKB-10", "Holat"])
    rows = sorted(queryset.select_related("doctor__specialty", "booking__slot"),
                  key=lambda n: (n.visit_date, n.visit_time))
    for n in rows:
        d = n.the_doctor
        vit, meds = n.vitals or {}, n.medications or []
        status = "tasdiqlangan" if n.status == "final" else "qoralama"
        patient = n.patient_label
        ws.append([
            n.id, n.booking_id or "bot", n.visit_date, n.visit_time,
            d.full_name if d else "", d.specialty.name if d else "", patient, n.phone,
            *[getattr(n, key) or "" for key, _ in VisitNote.PATIENT_FIELDS[1:]],
            *[getattr(n, key) or "" for key, _ in VisitNote.FIELDS[:3]],
            *[vit.get(key, "") for key, _ in VisitNote.VITALS],
            n.diagnosis, n.icd10,
            n.plan, "\n".join(f"{i}) {med_line(m)}" for i, m in enumerate(meds, 1)),
            n.tests_ordered, n.allergies, n.next_visit,
            status,
            timezone.localtime(n.finalized_at).strftime("%Y-%m-%d %H:%M") if n.finalized_at else "",
            timezone.localtime(n.updated_at).strftime("%Y-%m-%d %H:%M"),
        ])
        for m in meds:
            wm.append([n.id, n.booking_id or "bot", n.visit_date, d.full_name if d else "", patient,
                       *[m.get(k, "") for k, _ in VisitNote.MED_KEYS], n.diagnosis, n.icd10, status])
    # «DMED uchun»: DMED'ga qo'lda kiritiladigan asosiy maydonlar bitta qatorda (rasmiy shablon emas)
    wd = wb.create_sheet("DMED uchun")
    wd.append(["Qabul sanasi", "Bemor F.I.Sh.", "Tug'ilgan sana / yosh", "Jinsi", "Manzil", "Telefon",
               "Pasport", "JSHSHIR", "Shifokor",
               "Mutaxassislik", "Shikoyat", "Anamnez", "Ko'rik va ko'rsatkichlar", "Tashxis", "MKB-10",
               "Davolash (dorilar)", "Tavsiyalar", "Tahlillar", "Keyingi qabul", "Holat"])
    for n in rows:
        d, vit = n.the_doctor, n.vitals or {}
        vit_line = ", ".join(f"{label}: {vit[k]}" for k, label in VisitNote.VITALS if vit.get(k))
        exam = "\n".join(x for x in [n.examination, vit_line] if x)
        wd.append([n.visit_date, n.patient_label, n.patient_birth, n.patient_gender, n.patient_address, n.phone,
                   n.patient_passport, n.patient_pinfl,
                   d.full_name if d else "", d.specialty.name if d else "", n.complaint, n.history, exam,
                   n.diagnosis, n.icd10, "\n".join(med_line(m) for m in (n.medications or [])), n.plan,
                   n.tests_ordered, n.next_visit, "tasdiqlangan" if n.status == "final" else "qoralama"])
    if report:
        wr = wb.create_sheet("Oylik hisobot", 0)
        wr.append(["Ko'rsatkich", "Qiymat"])
        for label, value in report.get("summary", []):
            wr.append([label, value])
        wr.append([])
        wr.append(["MKB-10", "Tashxis", "Soni"])
        for code, dx, cnt in report.get("icd", []):
            wr.append([code, dx, cnt])
        wr.append([])
        wr.append(["Dori", "Necha marta tayinlangan"])
        for name, cnt in report.get("meds", []):
            wr.append([name, cnt])
        for cell in wr[1]:
            cell.font = Font(bold=True)
        wr.column_dimensions["A"].width = 34
        wr.column_dimensions["B"].width = 40
        wr.column_dimensions["C"].width = 10
    style(ws, [9, 9, 12, 7, 24, 18, 26, 15, 14, 9, 30] + [36, 36, 36] + [12] * len(VisitNote.VITALS)
          + [30, 10, 36, 40, 28, 18, 26] + [13, 17, 17])
    style(wm, [9, 9, 12, 24, 26, 26, 14, 30, 14, 30, 10, 13])
    style(wd, [12, 26, 14, 9, 24, 15, 24, 18, 36, 36, 40, 30, 10, 40, 36, 30, 18, 13])

    stamp = timezone.localtime().strftime("%Y%m%d_%H%M")
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="{filename_prefix}_{stamp}.xlsx"'
    wb.save(response)
    return response
