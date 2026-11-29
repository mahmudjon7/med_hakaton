# Qabul AI — xususiy klinikalar uchun o'zbek tilidagi AI platforma

**Bemor uchun:** shikoyatini o'z so'zi bilan yozadi («tishim og'riyapti, Chilonzorda turaman») yoki joylashuvini
yuboradi — AI eng yaqin hamkor klinikani va mos shifokorni topadi, bo'sh vaqtni ko'rsatadi va qabulga yozadi.

**Shifokor uchun (AI-kotib):** qabul suhbatini yozib oladi yoki klinika botiga audio yuboradi — AI shikoyat,
ko'rsatkichlar, tashxis (MKB-10 taklifi) va dorilarni ajratib, tayyor tibbiy yozuv, **Excel** va **JSON** beradi.

> Zakovat Hackaton, «Sog'liq» yo'nalishi. MVP — **barcha klinika va bemor ma'lumotlari soxta (demo)**.
> AI tashxis qo'ymaydi va dori tavsiya qilmaydi; shoshilinch belgilarda 103 ga yo'naltiradi.

## Imkoniyatlar

| Kim | Nima qiladi | Qayerda |
|---|---|---|
| **Bemor** | Landing (Qabul AI va AI-kotib haqida) | `/` |
| | AI yordamchi: manzil yoki 📍 joylashuv bo'yicha eng yaqin klinikalar (hamkorlar birinchi, yonida ochiq xaritadagi boshqa shifoxonalar), qabulga yozish | `/ai/` |
| | Bitta klinika sayti — AI chat faqat shu klinikaga yozadi | `/k/<klinika>/` |
| | Klinikaning Telegram boti (har klinikaning o'z boti) | `bot/main.py` |
| **Shifokor** | O'z paneli: qabullari, jadvali, «Mening ma'lumotlarim» | `/panel/` |
| | AI-kotib: mikrofon, audio fayl (mp3/ogg/m4a/wav) yoki matn → tuzilgan yozuv → tasdiqlash → chop etish, Excel, JSON | `/panel/notes/` |
| | Botda: paneldan kalit oladi → botga yuboradi → audio yuboradi → yozuv, Excel va JSON botning o'zida | Telegram |
| **Klinika admini** | Qabullar (jonli), shifokorlar, jadval, xodim turlari, shifokorlarga login berish | `/panel/` |
| **Platforma egasi** | Klinikalar, obuna, Telegram tokenlari, joylashuv, hamkor bo'lmagan shifoxonalar | `/super/` |

**Asosiy tamoyil — mantiq kodda, modelda emas.** Bo'sh vaqt, band qilish (atomik: ikki kishi bir vaqtga
yozila olmaydi), sana, masofa, telefon tekshiruvi — Python kodida. Gemini faqat tilni tushunadi va tool chaqiradi.

## Tez ishga tushirish (lokal)

Kerak: Python 3.11+ (3.13 tavsiya), [Gemini API kaliti](https://aistudio.google.com/).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                       # DJANGO_SECRET_KEY, GEMINI_API_KEYS, BOT_SHARED_SECRET
python manage.py migrate
python manage.py prepare_demo --owner      # demo klinika + 3 ta hakam akkaunti (parol chiqadi)
python manage.py seed_regions_demo         # ixtiyoriy: har viloyatda demo hamkor klinika (3 shifokor)
python manage.py runserver
```

Telegram bot (ixtiyoriy): Super panel → klinika → bot tokeni, so'ng alohida terminalda `python -m bot.main`.

**Akkauntlar** (`prepare_demo`, parol buyruq chiqishida yoki `JURY_PASSWORD` dan):

| Login | Panel |
|---|---|
| `hakam` | Klinika admini |
| `hakam_shifokor` | Shifokor: AI-kotib, bot kaliti |
| `hakam_platforma` | Super panel |

## Serverga joylash (Docker)

```bash
docker compose up -d --build     # web + bot + caddy (HTTPS avtomatik); .env da DOMAIN
```

Batafsil (server tayyorlash, bazani ko'chirish, zaxira, yangilash): [deploy/DEPLOY.md](deploy/DEPLOY.md).

## Testlar

```bash
pytest                      # 236 test: jadval, parallel band qilish, AI tool'lari, yo'naltirish, rollar,
                            # klinikalar izolyatsiyasi, bot API, barcha sahifalar har rol bilan
python eval/run_eval.py     # 20 ta o'zbekcha dialog haqiqiy Gemini bilan -> docs/EVAL.md (natija: 20/20)
```

## Tuzilma

```
config/         Django sozlamalari va URL'lar
core/           modellar, bot API, buyruqlar (prepare_demo, seed_regions_demo, import_osm_hospitals, backup_db)
  services/     scheduling (jadval), tools + chat (klinika AI), router + places (eng yaqin klinika), llm (Gemini)
panel/          klinika va shifokor paneli, AI-kotib
superpanel/     platforma egasi paneli
public/         landing, AI chat, klinika sahifasi, ochiq API
bot/            Telegram botlar (bemor rejimi va shifokor AI-kotib rejimi)
prompts/        AI ko'rsatmalari (o'zbekcha)
eval/           o'zbekcha dialoglar va baholash skripti
deploy/         Docker (Caddyfile, entrypoint) va qo'lda joylash fayllari
docs/           DECISIONS.md (qarorlar jurnali), EVAL.md (sinov natijalari)
```

## Xavfsizlik va maxfiylik

- Kalitlar faqat `.env` da (repoga tushmaydi). Bir nechta Gemini kaliti: biri ishlamasa keyingisi.
- Har klinika faqat o'z ma'lumotini, har shifokor faqat o'zini ko'radi (kodda va testlarda tekshirilgan).
- AI-kotib audio saqlamaydi — faqat matn va tuzilgan yozuv; yozuvni shifokor tasdiqlaydi.
- Bepul Gemini tarifida yuborilgan matnlar Google tomonidan ishlatilishi mumkin — **haqiqiy bemor ma'lumoti
  faqat pullik tarifda**. Telegram tokenlari bazada ochiq saqlanadi (MVP; production uchun shifrlash kerak).
- Hamkor bo'lmagan shifoxonalar ma'lumoti: © OpenStreetMap hissadorlari (ODbL).
