from django.contrib import admin

from .exports import bookings_csv_response
from .models import Booking, Conversation, Doctor, Message, Slot, Specialty


@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ("full_name", "specialty", "slot_minutes", "work_start", "work_end", "active")
    list_filter = ("specialty", "active")
    search_fields = ("full_name",)


@admin.register(Slot)
class SlotAdmin(admin.ModelAdmin):
    list_display = ("date", "start_time", "duration_minutes", "doctor", "status")
    list_filter = ("status", "doctor", "date")
    ordering = ("date", "start_time")
    date_hierarchy = "date"


@admin.action(description="Tanlanganlarni CSV ga eksport qilish")
def export_bookings_csv(modeladmin, request, queryset):
    return bookings_csv_response(queryset)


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


from .models import OtherHospital  # noqa: E402


@admin.register(OtherHospital)
class OtherHospitalAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "district", "phone", "active")
    list_filter = ("active",)
    search_fields = ("name", "district", "address")
