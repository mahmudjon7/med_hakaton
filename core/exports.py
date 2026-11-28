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


def notes_xlsx_response(queryset, filename_prefix="tibbiy_yozuvlar"):
    """Tibbiy yozuvlar (AI-kotib) — haqiqiy Excel .xlsx: har yozuv bitta qator.

    DMED/MIS integratsiyasi yo'q: bu fayl qo'lda ko'chirish yoki import uchun.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    from core.models import VisitNote

    wb = Workbook()
    ws = wb.active
    ws.title = "Yozuvlar"
    head = (["Yozuv ID", "Qabul ID", "Sana", "Soat", "Shifokor", "Mutaxassislik", "Bemor", "Telefon"]
            + [label for _, label in VisitNote.FIELDS]
            + ["Holat", "Tasdiqlangan", "O'zgartirilgan"])
    ws.append(head)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2563EB")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    rows = queryset.select_related("booking__slot__doctor__specialty").order_by(
        "booking__slot__date", "booking__slot__start_time")
    for n in rows:
        b = n.booking
        ws.append([
            n.id, b.id, b.slot.date, b.slot.start_time.strftime("%H:%M"),
            b.slot.doctor.full_name, b.slot.doctor.specialty.name, b.patient_name, b.phone,
            *[getattr(n, key) or "" for key, _ in VisitNote.FIELDS],
            "tasdiqlangan" if n.status == "final" else "qoralama",
            timezone.localtime(n.finalized_at).strftime("%Y-%m-%d %H:%M") if n.finalized_at else "",
            timezone.localtime(n.updated_at).strftime("%Y-%m-%d %H:%M"),
        ])
    widths = [9, 9, 12, 7, 24, 18, 22, 15] + [40] * len(VisitNote.FIELDS) + [13, 17, 17]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row[2].number_format = "DD.MM.YYYY"
    ws.freeze_panes = "A2"

    stamp = timezone.localtime().strftime("%Y%m%d_%H%M")
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="{filename_prefix}_{stamp}.xlsx"'
    wb.save(response)
    return response
