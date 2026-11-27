"""Mavjud ma'lumotni (bitta klinikali davr) birinchi klinikaga o'tkazadi. Hech narsa o'chirilmaydi."""
import os

from django.db import migrations


def forwards(apps, schema_editor):
    Clinic = apps.get_model("core", "Clinic")
    Specialty = apps.get_model("core", "Specialty")
    Conversation = apps.get_model("core", "Conversation")
    if not (Specialty.objects.filter(clinic__isnull=True).exists()
            or Conversation.objects.filter(clinic__isnull=True).exists()):
        return
    clinic = Clinic.objects.order_by("id").first()
    if clinic is None:
        clinic = Clinic.objects.create(
            name="Birinchi klinika",
            slug="klinika-1",
            address=os.getenv("CLINIC_ADDRESS", ""),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        )
    Specialty.objects.filter(clinic__isnull=True).update(clinic=clinic)
    Conversation.objects.filter(clinic__isnull=True).update(clinic=clinic)


class Migration(migrations.Migration):
    dependencies = [("core", "0006_clinic_multitenant")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
