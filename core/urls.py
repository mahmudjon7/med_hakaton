from django.urls import path

from . import views

urlpatterns = [
    path("api/chat", views.api_chat, name="api_chat"),
    path("api/voice", views.api_voice, name="api_voice"),
    path("api/bots", views.api_bots, name="api_bots"),
    path("chat/", views.chat_page, name="chat_page"),
    path("c/<slug:slug>/chat/", views.clinic_chat_page, name="clinic_chat_page"),
]
