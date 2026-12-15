from django.contrib.auth import views as auth_views
from django.urls import path

from core.demo import DemoLoginView

from . import ai_views, mobile_views, views, sinov_views

app_name = "panel"

urlpatterns = [
    path("login/", DemoLoginView.as_view(), name="login"),  # demo rejimda "Hakam bo'lsangiz" tugmasi
    path("logout/", auth_views.LogoutView.as_view(next_page="panel:login"), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("kengaytma/", ai_views.extension, name="extension"),
    path("kengaytma/<int:pk>/kalit/", ai_views.extension_key, name="extension_key"),
    path("kengaytma/qabul-ai-kengaytma.zip", ai_views.extension_zip, name="extension_zip"),
    path("telefon/", mobile_views.phone, name="phone"),
    path("telefon/<int:pk>/qr/", mobile_views.phone_qr, name="phone_qr"),
    path("kunlik/", ai_views.daily, name="daily"),
    path("sinov/", sinov_views.sinov, name="sinov"),
    path("sinov/process/", sinov_views.sinov_process, name="sinov_process"),
    path("sinov/save/", sinov_views.sinov_save, name="sinov_save"),
    path("sinov/reset/", sinov_views.sinov_reset, name="sinov_reset"),
    path("sinov/natijalar.csv", sinov_views.sinov_csv, name="sinov_csv"),
    path("kunlik/savol/", ai_views.daily_ask, name="daily_ask"),
    path("manifest.webmanifest", ai_views.manifest, name="manifest"),
    path("icon.svg", ai_views.icon, name="icon"),
    path("export.csv", views.export_csv, name="export_csv"),
    path("live/", views.live_stamp, name="live"),
    path("bookings/<int:pk>/cancel/", views.booking_cancel, name="booking_cancel"),
    path("doctors/", views.doctors, name="doctors"),
    path("doctors/new/", views.doctor_form, name="doctor_new"),
    path("doctors/<int:pk>/edit/", views.doctor_form, name="doctor_edit"),
    path("doctors/<int:pk>/delete/", views.doctor_delete, name="doctor_delete"),
    path("doctors/<int:pk>/schedule/", views.doctor_schedule, name="doctor_schedule"),
    path("doctors/<int:pk>/regenerate/", views.doctor_regenerate, name="doctor_regenerate"),
    path("doctors/<int:pk>/access/", views.doctor_access, name="doctor_access"),
    path("doctors/<int:pk>/bot-key/", views.doctor_bot_key, name="doctor_bot_key"),
    path("doctors/<int:pk>/bot-unlink/", views.doctor_bot_unlink, name="doctor_bot_unlink"),
    path("slots/<int:pk>/toggle/", views.slot_toggle, name="slot_toggle"),
    path("bookings/<int:booking_pk>/note/", views.note_page, name="note"),
    path("bookings/<int:booking_pk>/note/process/", views.note_process, name="note_process"),
    path("bookings/<int:booking_pk>/note/save/", views.note_save, name="note_save"),
    path("notes/", views.notes, name="notes"),
    path("notes/new/", views.note_new, name="note_new"),
    path("notes/new/process/", views.note_new_process, name="note_new_process"),
    path("notes/new/save/", views.note_new_save, name="note_new_save"),
    path("hisobot/", views.report, name="report"),  # oylik hisobot + Excel (DMED uchun varaq)
    path("notes/export.xlsx", views.notes_export, name="notes_export"),
    path("notes/<int:pk>/", views.note_detail, name="note_detail"),
    path("notes/<int:pk>/process/", views.note_process_pk, name="note_process_pk"),
    path("notes/<int:pk>/save/", views.note_save_pk, name="note_save_pk"),
    path("notes/<int:pk>/print/", views.note_print, name="note_print"),
    path("notes/<int:pk>.json", views.note_json, name="note_json"),
    path("specialties/", views.specialties, name="specialties"),
    path("specialties/new/", views.specialty_form, name="specialty_new"),
    path("specialties/<int:pk>/edit/", views.specialty_form, name="specialty_edit"),
    path("specialties/<int:pk>/delete/", views.specialty_delete, name="specialty_delete"),
]
