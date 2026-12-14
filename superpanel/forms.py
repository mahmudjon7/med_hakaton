import re

import httpx
from django import forms
from django.contrib.auth import get_user_model

from core.models import Clinic, OtherHospital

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


COORDS_RE = re.compile(r"(-?\d{1,2}\.\d{3,})\s*[, ]\s*(-?\d{1,3}\.\d{3,})")
GMAPS_AT_RE = re.compile(r"@(-?\d{1,2}\.\d+),(-?\d{1,3}\.\d+)")
GMAPS_D_RE = re.compile(r"!3d(-?\d{1,2}\.\d+)!4d(-?\d{1,3}\.\d+)")
YANDEX_LL_RE = re.compile(r"[?&](?:ll|pt)=(-?\d{1,3}\.\d+)(?:%2C|,)(-?\d{1,2}\.\d+)")


def parse_location(text):
    """'41.2995, 69.2401', Google Maps yoki Yandex xarita havolasidan (lat, lng). Topilmasa None."""
    text = (text or "").strip()
    if not text:
        return None
    for rx in (GMAPS_D_RE, GMAPS_AT_RE):
        m = rx.search(text)
        if m:
            return float(m.group(1)), float(m.group(2))
    m = YANDEX_LL_RE.search(text)
    if m:  # Yandex: ll=uzunlik,kenglik
        return float(m.group(2)), float(m.group(1))
    m = COORDS_RE.search(text)
    if m:
        return float(m.group(1)), float(m.group(2))
    return None


class ClinicForm(forms.ModelForm):
    location = forms.CharField(
        label="Xaritadagi joyi", required=False, max_length=600,
        help_text="Google Maps / Yandex havolasi yoki koordinata (41.2995, 69.2401). Bosh sahifadagi AI bemorni "
                  "eng yaqin klinikaga shu bo'yicha yo'naltiradi.")

    class Meta:
        model = Clinic
        fields = ["name", "slug", "kind", "address", "district", "landmark", "phone", "monthly_price", "paid_until", "active",
                  "telegram_bot_token", "store_audio", "notes"]
        widgets = {
            "paid_until": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "telegram_bot_token": forms.PasswordInput(render_value=True, attrs={"autocomplete": "off"}),
        }
        help_texts = {
            "slug": "Kichik lotin harf, raqam va '-'. Klinika subdomeni: <qisqa-nom>.sayt-domeni (sayt va /admin panel).",
            "paid_until": "Shu kungacha to'langan. Bo'sh qoldirilsa — cheklovsiz (sinov uchun).",
            "telegram_bot_token": "Klinika @BotFather dan oladi. Saqlashda Telegram orqali tekshiriladi.",
            "active": "O'chirilsa, bot bemorlarga \"xizmat vaqtincha to'xtatilgan\" deydi.",
            "district": "Masalan: Toshkent sh., Chilonzor tumani",
            "landmark": "Masalan: Chilonzor metrosi yonida, Oloy bozori ro'parasida",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.latitude is not None and not self.is_bound:
            self.initial["location"] = f"{self.instance.latitude:.6f}, {self.instance.longitude:.6f}"
        self.fields["kind"].required = False   # yuborilmasa — oldingi qiymat (yangi bo'lsa oddiy klinika)

    def clean_kind(self):
        return self.cleaned_data.get("kind") or self.instance.kind or Clinic.CLINIC

    def clean_slug(self):
        from core.middleware import RESERVED_SUBDOMAINS
        slug = (self.cleaned_data.get("slug") or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,48}[a-z0-9])?", slug):
            raise forms.ValidationError("Faqat kichik lotin harf, raqam va '-' (boshi va oxiri harf/raqam) — "
                                        "bu klinika subdomeni bo'ladi.")
        if slug in RESERVED_SUBDOMAINS:
            raise forms.ValidationError("Bu nom band (tizim uchun). Boshqa nom tanlang.")
        return slug

    def clean_location(self):
        raw = self.cleaned_data.get("location", "").strip()
        if not raw:
            self.coords = (None, None)
            return ""
        coords = parse_location(raw)
        if coords is None:
            raise forms.ValidationError("Joyni aniqlab bo'lmadi. Google Maps'da joyni bosib, koordinatani "
                                        "(41.2995, 69.2401) nusxalang yoki to'liq havolani qo'ying.")
        lat, lng = coords
        if not (37.0 <= lat <= 45.7 and 55.9 <= lng <= 73.2):
            raise forms.ValidationError("Koordinata O'zbekistondan tashqarida. Kenglik va uzunlik joyi almashmaganini tekshiring.")
        self.coords = coords
        return raw

    def clean_telegram_bot_token(self):
        if self.fields["telegram_bot_token"].disabled:  # demo rejim: token o'zgarmaydi
            self.bot_username = self.instance.telegram_bot_username or ""
            return self.instance.telegram_bot_token or ""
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
        if hasattr(self, "coords"):
            self.instance.latitude, self.instance.longitude = self.coords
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


class OtherHospitalForm(forms.ModelForm):
    """Biz bilan ishlamaydigan shifoxona (faqat ma'lumot). Joy — xuddi klinikadagidek havola yoki koordinata."""

    location = forms.CharField(
        label="Xaritadagi joyi", required=False, max_length=600,
        help_text="Google Maps / Yandex havolasi yoki koordinata (41.2995, 69.2401). Joysiz shifoxona AI'da faqat "
                  "tuman nomi mos kelganda chiqadi.")

    class Meta:
        model = OtherHospital
        fields = ["name", "kind", "services", "district", "address", "landmark", "phone", "active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.latitude is not None and not self.is_bound:
            self.initial["location"] = f"{self.instance.latitude:.6f}, {self.instance.longitude:.6f}"

    clean_location = ClinicForm.clean_location

    def save(self, commit=True):
        if hasattr(self, "coords"):
            self.instance.latitude, self.instance.longitude = self.coords
        return super().save(commit)
