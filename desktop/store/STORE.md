# Chrome Web Store'ga joylash — «Qabul AI — AI-kotib»

Hammasi tayyor; faqat sizning qadamlaringiz (akkaunt, to'lov, yuborish) qoldi.

## 0. Bir marta: domen
Do'kondagi kengaytma bitta server manziliga ulanadi. IP yoki `sslip.io` emas, **HTTPS domen** kerak
(masalan, `https://qabul.byteforce-team.uz`). Domen ulangach:

    .venv\Scripts\python.exe desktop\store\build_store.py --server https://DOMEN

→ `desktop/build/qabul-ai-chrome-store.zip` (manifest zip ildizida). Maxfiylik sahifasi: `https://DOMEN/maxfiylik/`
(.env'da `PRIVACY_CONTACT=` ga aloqa email/telefonini yozing — sahifada ko'rinadi).

## 1. Dasturchi akkaunti
https://chrome.google.com/webstore/devconsole → Google akkaunt bilan kiring → bir martalik 5 $ to'lov →
dasturchi nomi va email tasdiqlash. (To'lovni o'zingiz qilasiz.)

## 2. «New item» → zip'ni yuklang

## 3. Store listing
- **Nomi:** Qabul AI — AI-kotib (manifestdan)
- **Qisqa tavsif:** manifestdagi `description`
- **To'liq tavsif:**

  > Qabul AI — shifokorlar uchun AI-kotib. Qabul paytida «Yozish» tugmasini bosing va bemor bilan odatdagidek
  > gaplashing. AI suhbatdan tibbiy yozuv tuzadi (shikoyat, anamnez, ko'rik, shifokor aytgan tashxis, tavsiyalar)
  > va brauzerda ochiq turgan tibbiy forma (DMED va boshqa tizimlar) maydonlarini o'zi to'ldiradi.
  >
  > • Kengaytma hech qachon «Saqlash» yoki boshqa tugmani bosmaydi — shifokor tekshirib, o'zi saqlaydi.
  > • Kirish — klinika panelidan olingan shaxsiy kalit bilan (QK-XXXX-XXXX). Login/parol ham ishlaydi.
  > • Mikrofon faqat «Yozish» bosilganda ishlaydi.
  > • Kengaytma Qabul AI'ga ulangan klinikalar xodimlari uchun.

- **Kategoriya:** Productivity (Ish unumdorligi) · **Til:** O'zbek
- **Rasmlar:** `desktop/store/media/screen1.png`, `screen2.png` (1280×800), kichik promo `promo_440x280.png`.
  Ikonka 128×128 — zip ichida.

## 4. Privacy practices (shu matnlarni ko'chiring)
- **Single purpose:** Shifokor qabulini ovozdan matnga o'tkazib, ochiq tibbiy forma maydonlarini to'ldirish.
- **sidePanel:** Kengaytma interfeysi yon panelda ochiladi.
- **storage:** Kirish tokeni va server manzilini saqlash.
- **scripting:** Shifokor «Yozish»ni bosgan sahifadagi forma maydonlarini o'qish va qiymat yozish uchun content script kiritish.
- **Host permission (`<all_urls>`):** Klinikalar turli tibbiy tizimlardan (DMED, klinika ichki tizimlari) foydalanadi, ular
  turli domenlarda; kengaytma faqat shifokor tugmani bosgan joriy sahifada ishlaydi. Shuningdek o'z serverimizga ulanish.
- **Remote code:** No (barcha kod paket ichida).
- **Data usage** — belgilang: *Health information*, *Personally identifiable information* (bemor ismi, agar aytilsa),
  *Authentication information* (token). Tasdiqlang: sotilmaydi; asosiy vazifadan boshqa maqsadda ishlatilmaydi;
  kredit qobiliyatini aniqlash uchun ishlatilmaydi.
- **Privacy policy URL:** `https://DOMEN/maxfiylik/`

## 5. Distribution
- Boshlanishiga **Unlisted** (faqat havola bilan topiladi) — klinikalarga havola beriladi. Keyin Public qilish mumkin.
- «Submit for review». Tekshiruv odatda 1–7 kun (`<all_urls>` va tibbiy ma'lumot sababli uzoqroq bo'lishi mumkin).
  Tekshiruvchi kirishi uchun «Test instructions» ga demo kalit yozing (panelda oling; kalit 24 soat amal qiladi — yuborish
  kuni oling yoki demo rejimni ochiq qoldiring).

## Yangilash
`manifest.json` da `version` ni oshiring → `build_store.py` → devconsole'da «Package → Upload new package».
