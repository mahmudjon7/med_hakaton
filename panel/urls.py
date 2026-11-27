from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="panel/login.html",
                                                redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(next_page="panel:login"), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("export.csv", views.export_csv, name="export_csv"),
    path("live/", views.live_stamp, name="live"),
    path("bookings/<int:pk>/cancel/", views.booking_cancel, name="booking_cancel"),
    path("doctors/", views.doctors, name="doctors"),
    path("doctors/new/", views.doctor_form, name="doctor_new"),
    path("doctors/<int:pk>/edit/", views.doctor_form, name="doctor_edit"),
    path("doctors/<int:pk>/delete/", views.doctor_delete, name="doctor_delete"),
    path("doctors/<int:pk>/schedule/", views.doctor_schedule, name="doctor_schedule"),
    path("doctors/<int:pk>/regenerate/", views.doctor_regenerate, name="doctor_regenerate"),
    path("slots/<int:pk>/toggle/", views.slot_toggle, name="slot_toggle"),
    path("specialties/", views.specialties, name="specialties"),
    path("specialties/new/", views.specialty_form, name="specialty_new"),
    path("specialties/<int:pk>/edit/", views.specialty_form, name="specialty_edit"),
    path("specialties/<int:pk>/delete/", views.specialty_delete, name="specialty_delete"),
]
