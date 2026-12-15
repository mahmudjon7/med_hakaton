from django.urls import path

from . import views

app_name = "super"

urlpatterns = [
    path("", views.clinics, name="clinics"),
    path("clinics/new/", views.clinic_new, name="clinic_new"),
    path("clinics/<int:pk>/", views.clinic_detail, name="clinic_detail"),
    path("clinics/<int:pk>/extend/", views.clinic_extend, name="clinic_extend"),
    path("clinics/<int:pk>/trial/", views.clinic_trial, name="clinic_trial"),
    path("biznes/", views.biznes, name="biznes"),
    path("clinics/<int:pk>/toggle/", views.clinic_toggle, name="clinic_toggle"),
    path("clinics/<int:pk>/enter/", views.clinic_enter, name="clinic_enter"),
    path("clinics/<int:pk>/admins/add/", views.admin_add, name="admin_add"),
    path("clinics/<int:pk>/admins/<int:staff_id>/reset/", views.admin_reset, name="admin_reset"),
    path("clinics/<int:pk>/admins/<int:staff_id>/remove/", views.admin_remove, name="admin_remove"),
    path("others/", views.others, name="others"),
    path("others/new/", views.other_edit, name="other_new"),
    path("others/<int:pk>/", views.other_edit, name="other_edit"),
    path("others/<int:pk>/delete/", views.other_delete, name="other_delete"),
]
