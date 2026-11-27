import re

import httpx
from django import forms
from django.contrib.auth import get_user_model

from core.models import Clinic

TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,}$")


def telegram_get_me(token):
    """Tokenni Telegram orqali tekshiradi. Qaytaradi: bot username yoki None."""
    try:
        r = httpx.get(f"https://api.telegram.org/bot{token}/getMe", timeout=10)
        data = r.json()
    except (httpx.HTTPError, ValueError):
        return None
    if data.get("ok"):
        return data["result"].get("username")
    return None


class ClinicForm(forms.ModelForm):
    class Meta:
        model = Clinic
        fields = ["name", "slug", "address", "phone", "monthly_price", "paid_until", "active",
                  "telegram_bot_token", "notes"]
        widgets = {
            "paid_until": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "telegram_bot_token": forms.PasswordInput(render_value=True, attrs={"autocomplete": "off"}),
        }
        help_texts = {
            "slug": "Lotin harf, raqam va '-'. Veb-chat havolasi: /c/<qisqa-nom>/chat/",
            "paid_until": "Shu kungacha to'langan. Bo'sh qoldirilsa — cheklovsiz (sinov uchun).",
            "telegram_bot_token": "Klinika @BotFather dan oladi. Saqlashda Telegram orqali tekshiriladi.",
            "active": "O'chirilsa, bot bemorlarga \"xizmat vaqtincha to'xtatilgan\" deydi.",
        }

    def clean_telegram_bot_token(self):
        token = self.cleaned_data["telegram_bot_token"].strip()
        self.bot_username = ""
        if not token:
            return ""
        if not TOKEN_RE.match(token):
            raise forms.ValidationError("Token formati noto'g'ri (namuna: 123456789:AA...).")
        other = Clinic.objects.filter(telegram_bot_token=token).exclude(pk=self.instance.pk).first()
        if other:
            raise forms.ValidationError(f"Bu token allaqachon «{other.name}» klinikasida ishlatilgan.")
        if token == self.instance.telegram_bot_token and self.instance.telegram_bot_username:
            self.bot_username = self.instance.telegram_bot_username
            return token
        username = telegram_get_me(token)
        if not username:
            raise forms.ValidationError("Telegram bu tokenni qabul qilmadi. Tokenni @BotFather dan qayta nusxalang.")
        self.bot_username = username
        return token

    def save(self, commit=True):
        self.instance.telegram_bot_username = getattr(self, "bot_username", "") or ""
        return super().save(commit)


class ClinicAdminForm(forms.Form):
    username = forms.CharField(label="Klinika admini logini", max_length=150,
                               help_text="Klinika xodimi panelga shu login bilan kiradi. Parol avtomatik yaratiladi.")

    def clean_username(self):
        u = self.cleaned_data["username"].strip()
        if not re.match(r"^[\w.@+-]{3,150}$", u):
            raise forms.ValidationError("Login kamida 3 belgi: harf, raqam, . @ + - _")
        if get_user_model().objects.filter(username__iexact=u).exists():
            raise forms.ValidationError("Bu login band.")
        return u
