from django.contrib import admin
from django.urls import include, path

from panel.views import admin_entry

admin.site.site_header = "Qabul AI — texnik admin (Django)"
admin.site.site_title = "Qabul AI"

urlpatterns = [
    # /admin — bizning web admin panel: platforma egasi -> /super/, klinika admini -> /panel/
    path("admin/", admin_entry, name="admin_entry"),
    path("admin/<path:rest>", admin_entry),
    # Django'ning texnik admini (faqat superuser, kundalik ish uchun emas)
    path("django-admin/", admin.site.urls),
    path("panel/", include("panel.urls")),
    path("super/", include("superpanel.urls")),
    path("", include("core.urls")),
    path("", include("public.urls")),
]
