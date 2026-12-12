from django.urls import path

from . import bot_api, demo, desktop_api, views

urlpatterns = [
    path("api/chat", views.api_chat, name="api_chat"),
    path("api/bots", views.api_bots, name="api_bots"),
    path("api/tls-check", views.tls_check, name="tls_check"),  # Caddy: subdomen sertifikati
    path("api/demo-scribe", demo.demo_scribe, name="demo_scribe"),  # landing: ovoz -> yozuv (saqlanmaydi)
    path("demo/kalit/", demo.demo_key, name="demo_key"),  # hakamlar: AI-kotib bot kaliti bir bosishda
    path("demo/<str:role>/", demo.demo_enter, name="demo_enter"),  # hakamlar: parolsiz demo
    # bot: shifokor rejimi (AI-kotib Telegram orqali)
    path("api/desktop/config", desktop_api.config, name="desktop_config"),
    path("api/desktop/login", desktop_api.login, name="desktop_login"),
    path("api/desktop/logout", desktop_api.logout, name="desktop_logout"),
    path("api/desktop/me", desktop_api.me, name="desktop_me"),
    path("api/desktop/scribe", desktop_api.scribe, name="desktop_scribe"),
    path("api/desktop/map", desktop_api.map_fields, name="desktop_map"),
    path("api/desktop/notes", desktop_api.notes, name="desktop_notes"),
    path("api/desktop/notes/<int:pk>", desktop_api.note_detail, name="desktop_note_detail"),
    path("api/desktop/notes/<int:pk>/save", desktop_api.note_save, name="desktop_note_save"),
    path("api/bot/link", bot_api.bot_link, name="bot_link"),
    path("api/bot/unlink", bot_api.bot_unlink, name="bot_unlink"),
    path("api/bot/scribe", bot_api.bot_scribe, name="bot_scribe"),
    path("api/bot/notes/<int:pk>.xlsx", bot_api.bot_note_xlsx, name="bot_note_xlsx"),
    path("api/bot/notes/<int:pk>.json", bot_api.bot_note_json, name="bot_note_json"),
    path("api/bot/notes/<int:pk>/save", bot_api.bot_note_save, name="bot_note_save"),
    path("chat/", views.chat_page, name="chat_page"),
    path("c/<slug:slug>/chat/", views.clinic_chat_page, name="clinic_chat_page"),
]
