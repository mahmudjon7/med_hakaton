import csv

from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone

from .models import Booking, Conversation, Doctor, Message, Slot, Specialty


@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ("full_name", "specialty", "active")
    list_filter = ("specialty", "active")
    search_fields = ("full_name",)


@admin.register(Slot)
class SlotAdmin(admin.ModelAdmin):
    list_display = ("date", "start_time", "doctor", "status")
    list_filter = ("status", "doctor", "date")
    ordering = ("date", "start_time")
    date_hierarchy = "date"


@admin.action(description="Tanlanganlarni CSV ga eksport qilish")
def export_bookings_csv(modeladmin, request, queryset):
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="qabullar_{stamp}.csv"'
    response.write("﻿")  # UTF-8 BOM — Excel o'zbekcha harflarni to'g'ri ochadi
    writer = csv.writer(response)
    writer.writerow(["ID", "Sana", "Soat", "Shifokor", "Mutaxassislik", "Bemor", "Telefon", "Kanal", "Holat", "Yaratilgan"])
    for b in queryset.select_related("slot__doctor__specialty"):
        writer.writerow([
            b.id,
            b.slot.date.isoformat(),
            b.slot.start_time.strftime("%H:%M"),
            b.slot.doctor.full_name,
            b.slot.doctor.specialty.name,
            b.patient_name,
            b.phone,
            b.get_channel_display(),
            b.get_status_display(),
            timezone.localtime(b.created_at).strftime("%Y-%m-%d %H:%M"),
        ])
    return response


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("slot_date", "slot_time", "doctor", "patient_name", "phone", "channel", "status", "created_at")
    list_filter = ("slot__date", "slot__doctor", "channel", "status")
    search_fields = ("patient_name", "phone")
    list_select_related = ("slot__doctor",)
    actions = [export_bookings_csv]
    readonly_fields = ("created_at",)

    @admin.display(description="Sana", ordering="slot__date")
    def slot_date(self, obj):
        return obj.slot.date

    @admin.display(description="Soat", ordering="slot__start_time")
    def slot_time(self, obj):
        return obj.slot.start_time.strftime("%H:%M")

    @admin.display(description="Shifokor", ordering="slot__doctor__full_name")
    def doctor(self, obj):
        return obj.slot.doctor.full_name


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("role", "content", "created_at")
    can_delete = False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("channel", "external_id", "created_at")
    list_filter = ("channel",)
    inlines = [MessageInline]
