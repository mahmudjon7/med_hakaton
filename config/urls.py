from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

admin.site.site_header = "Qabul AI — klinika paneli"
admin.site.site_title = "Qabul AI"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("panel/", include("panel.urls")),
    path("super/", include("superpanel.urls")),
    path("", include("core.urls")),
    path("", RedirectView.as_view(pattern_name="panel:dashboard", permanent=False)),
]
