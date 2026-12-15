from django.urls import path

from . import api, views

app_name = "public"

urlpatterns = [
    path("", views.home, name="home"),
    path("ai/", views.ai_chat, name="ai"),
    path("maxfiylik/", views.privacy, name="privacy"),
    path("test-karta/", views.test_karta, name="test_karta"),  # hakamlar uchun DMED'ga o'xshash sinov forma
    path("k/<slug:slug>/", views.clinic_page, name="clinic"),
    # ochiq API (bemorlar sayti)
    path("api/public/csrf", api.api_csrf, name="api_csrf"),
    path("api/public/clinics", api.api_clinics, name="api_clinics"),
    path("api/public/c/<slug:slug>", api.api_clinic, name="api_clinic"),
    path("api/public/c/<slug:slug>/days", api.api_days, name="api_days"),
    path("api/public/c/<slug:slug>/slots", api.api_slots, name="api_slots"),
    path("api/public/c/<slug:slug>/book", api.api_book, name="api_book"),
]
