from django.urls import path

from . import bot_api, demo, views

urlpatterns = [
    path("api/chat", views.api_chat, name="api_chat"),
    path("api/bots", views.api_bots, name="api_bots"),
    path("api/tls-check", views.tls_check, name="tls_check"),  # Caddy: subdomen sertifikati
    path("api/demo-scribe", demo.demo_scribe, name="demo_scribe"),  # landing: ovoz -> yozuv (saqlanmaydi)
    path("demo/kalit/", demo.demo_key, name="demo_key"),  # hakamlar: AI-kotib bot kaliti bir bosishda
    path("demo/<str:role>/", demo.demo_enter, name="demo_enter"),  # hakamlar: parolsiz demo
    # bot: shifokor rejimi (AI-kotib Telegram orqali)
    path("api/bot/link", bot_api.bot_link, name="bot_link"),
    path("api/bot/unlink", bot_api.bot_unlink, name="bot_unlink"),
    path("api/bot/scribe", bot_api.bot_scribe, name="bot_scribe"),
    path("api/bot/notes/<int:pk>.xlsx", bot_api.bot_note_xlsx, name="bot_note_xlsx"),
    path("api/bot/notes/<int:pk>.json", bot_api.bot_note_json, name="bot_note_json"),
    path("api/bot/notes/<int:pk>/save", bot_api.bot_note_save, name="bot_note_save"),
    path("chat/", views.chat_page, name="chat_page"),
    path("c/<slug:slug>/chat/", views.clinic_chat_page, name="clinic_chat_page"),
]
