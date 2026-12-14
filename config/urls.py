from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from panel.views import admin_entry

admin.site.site_header = "Qabul AI — texnik admin (Django)"
admin.site.site_title = "Qabul AI"

urlpatterns = [
    # /admin — bizning web admin panel: platforma egasi -> /super/, klinika admini -> /panel/
    path("admin/", admin_entry, name="admin_entry"),
    path("admin/<path:rest>", admin_entry),
    path("panel/", include("panel.urls")),
    path("103/", include("ambulance.urls")),
    path("super/", include("superpanel.urls")),
    path("", include("core.urls")),
    path("", include("public.urls")),
]

# Django'ning texnik admini — ochiq internetda YO'Q. Faqat .env da DJANGO_ADMIN=1 bo'lsa (lokal texnik ish uchun).
if settings.DJANGO_ADMIN:
    urlpatterns.insert(0, path("django-admin/", admin.site.urls))
