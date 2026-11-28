# Qabul AI — klinikalar uchun o'zbek tilidagi AI registrator

Bemor klinika saytida yoki Telegram botida o'z so'zi bilan yozadi ("ikki kundan beri boshim og'riyapti, ertaga kelsam bo'ladimi?") — AI klinikadagi mos mutaxassisni taklif qiladi, kerakli hujjatlarni aytadi, jadvaldan bo'sh vaqtni topadi va bemor tasdiqlagach qabulni band qiladi. Klinika panelida yangi qabul darhol ko'rinadi.

> Zakovat Hackaton, "Sog'liq" yo'nalishi. Hackathon MVP — **barcha ma'lumotlar soxta (demo)**.
> AI tashxis qo'ymaydi va dori tavsiya qilmaydi; shoshilinch belgilarda 103 ga yo'naltiradi.

## Nima bor

| Qism | Manzil | Kim uchun |
|---|---|---|
| Klinika sayti (AI landing + chat) | `/k/<slug>/` | Bemor |
| "Vaqtni o'zim tanlayman" forma | `/k/<slug>/?usul=forma` | Bemor |
| Telegram bot (bir jarayonda barcha klinikalar boti) | `bot/main.py` | Bemor |
| Klinika paneli: qabullar (real-time), shifokorlar, jadval, mutaxassisliklar, CSV | `/panel/` (yoki `/admin`) | Klinika registratori |
| **AI-kotib:** qabul suhbatini yozib olish (yoki matn) → tuzilgan tibbiy yozuv → shifokor tasdiqlaydi → chop etish / JSON | `/panel/bookings/<id>/note/`, `/panel/notes/` | Shifokor |
| Super panel: klinikalar, obuna, Telegram tokenlari, adminlar | `/super/` | Platforma egasi |
| Ochiq API (sayt/mobil ilova uchun) | `/api/public/...`, `/api/chat` | Frontend |

**Asosiy tamoyil — mantiq kodda, modelda emas.** Bo'sh vaqt qidirish, band qilish (atomik, ikki kishi bir vaqtga yozila olmaydi), sana, telefon tekshiruvi, tasdiq — Python kodida. Gemini faqat tilni tushunadi va tool chaqiradi; slot va mutaxassislikni o'ylab topa olmaydi.

## Tez ishga tushirish (lokal, ~10 daqiqa)

Kerak: Python 3.11+ (3.13 tavsiya), [Gemini API kaliti](https://aistudio.google.com/).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # GEMINI_API_KEY, DJANGO_SECRET_KEY, BOT_SHARED_SECRET ni to'ldiring
python manage.py migrate
python manage.py prepare_demo --owner   # Demo klinika + test akkauntlari (parol chiqadi)
python manage.py runserver
```

Oching:
- `http://127.0.0.1:8000/k/demo/` — bemorlar sayti (AI bilan yozilish)
- `http://127.0.0.1:8000/admin` — panel (`hakam` — klinika admini, `hakam_platforma` — Super panel)

Telegram bot (ixtiyoriy): Super panel → klinika → Telegram bot tokenini kiriting, so'ng alohida terminalda:

```bash
python -m bot.main
```

AI-kotibni ovoz bilan sinash ssenariysi: [docs/AI_KOTIB_SINOV.md](docs/AI_KOTIB_SINOV.md).

## Testlar va baholash

```bash
pytest                       # 144 test: jadval, parallel band qilish, tool'lar, chat, panel, klinikalar izolyatsiyasi, sayt API
python eval/run_eval.py      # 20 ta o'zbekcha dialog haqiqiy Gemini bilan -> docs/EVAL.md
```

## Tuzilma

```
config/        Django sozlamalari, URL
core/          modellar (Clinic, Doctor, Slot, Booking, ...), admin, API
  services/    scheduling.py (jadval), tools.py (AI tool'lar), chat.py (tool-loop), llm.py (Gemini)
panel/         klinika paneli           superpanel/  platforma paneli
public/        bemorlar sayti va ochiq API
bot/           Telegram botlar          prompts/     system prompt (o'zbekcha)
eval/          o'zbekcha dialoglar va baholash skripti
deploy/        serverga joylash (systemd, nginx, DEPLOY.md)
docs/          qarorlar (DECISIONS.md), eval natijasi, frontend topshirig'i, hakaton hujjatlari qoralamalari
```

## Hujjatlar

- [deploy/DEPLOY.md](deploy/DEPLOY.md) — Ubuntu VPS'ga joylash (gunicorn, nginx, HTTPS, bot)
- [docs/DECISIONS.md](docs/DECISIONS.md) — muhim qarorlar va topilgan xatolar jurnali
- [docs/EVAL.md](docs/EVAL.md) — o'zbekcha dialoglar bo'yicha baholash natijasi
- [docs/MVP_PASSPORT_NOTES.md](docs/MVP_PASSPORT_NOTES.md) — AI vositalari reyestri
- [FRONTEND_README.md](FRONTEND_README.md) — frontend dasturchi uchun topshiriq va API
- [docs/BRIEF.md](docs/BRIEF.md) — boshlang'ich topshiriq (brif)

## Xavfsizlik va maxfiylik

- Kalitlar faqat `.env` da (repoda yo'q). Telegram tokenlari bazada (MVP; production uchun shifrlash kerak).
- Bemordan faqat ism va telefon so'raladi; tibbiy tafsilot saqlanmaydi. Loglarda telefon maskalanadi.
- Bepul Gemini tarifida yuborilgan matnlar Google tomonidan ishlatilishi mumkin — **haqiqiy bemor ma'lumoti faqat pullik tarifda**.
- Har klinika faqat o'z ma'lumotini ko'radi (kodda va testlarda tekshirilgan).
