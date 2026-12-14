from django.urls import path

from . import views

app_name = "ambulance"

urlpatterns = [
    path("", views.home, name="home"),
    path("kirish/", views.login_view, name="login"),
    path("chiqish/", views.logout_view, name="logout"),
    path("yangi/", views.call_new, name="new"),
    path("<int:pk>/", views.call_detail, name="detail"),
    path("<int:pk>/audio/", views.call_audio, name="audio"),
    path("hisobot/", views.report, name="report"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("icon.svg", views.icon, name="icon"),
]
