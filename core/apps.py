from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core'

    def ready(self):
        from core.services import audio_store  # noqa: F401  (audio yozuvi o'chsa — shifrlangan fayl ham o'chadi)
