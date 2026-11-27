from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Qabul AI — klinika paneli"
admin.site.site_title = "Qabul AI"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("panel/", include("panel.urls")),
    path("", include("core.urls")),
]
