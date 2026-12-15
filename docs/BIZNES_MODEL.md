# Qabul AI — biznes model (loyiha)

> Raqamlar — hisob-kitob taxmini (2026-12). Haqiqiy xarajat birinchi qabullardan keyin
> super panel → «📈 Biznes» sahifasida o'lchanadi; narxlar shundan keyin aniqlashtiriladi.

## 1. Nima sotamiz
Shifokorning AI-kotibi: qabul suhbatini eshitadi, DMED formasini to'ldirib beradi, shifokor tekshirib o'zi saqlaydi.
- **Kompyuter:** Chrome kengaytmasi (DMED ustida) yoki Windows dasturi (Chrome'siz kompyuterlar uchun).
- **Telefon:** panelda QR → telefonga ilova o'rnatiladi.
- **103:** tez yordam brigadasi uchun alohida mobil ilova.
- **Admin panel:** shifokor va klinika admini uchun, AI kunlik hisobot bilan.

## 2. Kimga
Xususiy klinikalar va poliklinikalar (to'lovchi — klinika), keyin 103 stansiyalari.
4 ta klinika vakili bilan suhbat o'tkazildi — sinovga ham, oylik to'lovga ham tayyor.

## 3. Qanday sotamiz (SaaS)
1. **1 oy bepul sinov** — klinikaning shifokorlari to'liq ishlatadi.
2. Keyin **oylik obuna, shifokor boshiga**.
3. Hamma klinika bitta markaziy serverda (bizning backend va baza); har bir klinika o'z panelini ko'radi.

## 4. Xarajat (Gemini 3.5 Flash-Lite, pullik API)
Narx: kirish $0.30, chiqish $2.50 — 1 mln token uchun. 1 qabul (≈11 daqiqa ovoz) ≈ **$0.018**.
Jim joylar AI'ga yuborilmaydi, shuning uchun haqiqatda arzonroq chiqishi mumkin.

| Shifokorlar | Kuniga qabul | Oyiga qabul (24 kun) | AI xarajati / oy |
|---|---|---|---|
| 10 | 20 | 4 800 | ≈ $86 |
| 10 | 30 | 7 200 | ≈ $130 |
| 20 | 20 | 9 600 | ≈ $170 |
| 20 | 30 | 14 400 | ≈ $260 |

**1 shifokorga AI xarajati: ≈ $9–13 / oy.** Server (VPS) — oyiga bir necha o'n dollar, hamma klinikaga bitta.
Gemini Plus (ilova obunasi) API'ga yaramaydi; bepul API'da Google ma'lumotdan foydalanishi mumkin — bemor
ma'lumoti uchun faqat pullik API.

## 5. Narx taklifi (qaror sizda)
| | Taklif |
|---|---|
| Shifokor boshiga | **250 000 so'm / oy** (≈ $20) |
| AI xarajati | ≈ 110–165 ming so'm |
| Yalpi foyda | ≈ 85–140 ming so'm / shifokor (≈ 35–55 %) |

Misol: 10 shifokorli klinika → 2,5 mln so'm/oy tushum, AI ≈ 1,1–1,6 mln so'm.
To'liq transkripsiyani AI'dan qaytarishni o'chirsak, AI xarajati taxminan yarmiga tushadi.

## 6. O'z modelimizga o'tish
- Rozilik bergan klinikalardan: ovoz + AI qoralamasi + shifokor tuzatgan yozuv yig'iladi (shifrlangan).
- Model: **Whisper** (ovoz → matn, o'zbek tibbiy nutqiga o'qitiladi) + **Qwen 7B** (matn → DMED yozuvi).
- O'qitish: bulutda GPU ijarasi, bir necha soat (< $50).
- Ishlatish: bitta 24 GB GPU ≈ soatiga 90 qabul (20–30 shifokor). Ijara ≈ $200–400/oy yoki o'z GPU ≈ $2 000 bir marta.
- **Qachon foydali:** 50+ shifokorda yoki o'z GPU bilan — shunda AI xarajati qat'iy bo'ladi va shifokor ko'paygan sari
  bir shifokorga tushadigan narx kamayadi. 10–20 shifokorda Gemini arzonroq.
- O'tish: `.env` da `AI_PROVIDER=local` — kodni o'zgartirish shart emas.

## 7. Texnologiyalar
| Qism | Til / texnologiya |
|---|---|
| Backend (markaziy server, API, baza) | **Python — Django 5.2**, SQLite, gunicorn + Docker |
| Shifokor / admin paneli, super panel, biznes panel | Python (Django shablonlari) + HTML/CSS/JS |
| Mobil ilova (QR orqali), 103 ilovasi | **PWA** — HTML/CSS/JavaScript, Django xizmat qiladi |
| Chrome kengaytmasi (DMED) | **JavaScript** (Manifest V3) |
| Windows desktop dasturi (`QabulAI.exe`) | **C#** (.NET, WinForms) |
| Telegram bot | Python |
| AI | Google Gemini API (`google-genai`), keyin lokal model |
