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
