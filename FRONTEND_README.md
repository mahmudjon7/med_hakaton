# Qabul AI — Frontend topshirig'i (bemorlar sayti)

> Bu hujjat **frontend dasturchi** uchun. Backend tayyor va ishlayapti: Django + Gemini AI + Telegram bot.
> Sizning vazifangiz — bemorlar ko'radigan sahifalarni **o'zingizning dizayningiz** bilan qayta qilish.
> Tuzilish, oqim, matnlar va API **shu hujjatdagidek** qoladi. Dizayn (rang, shrift, joylashuv, animatsiya) — sizniki.
>
> Hozirgi ishlaydigan variant (namuna sifatida ko'ring): `http://127.0.0.1:8000/k/klinika-1/`

---

## 1. Mahsulot nima qiladi (qisqacha)

Qabul AI — klinikalar uchun onlayn yozilish xizmati. Bitta platformada ko'p klinika bor, **har klinikaning o'z sayti** bor.

Bemor klinika saytiga kiradi → **AI yordamchiga qayeri og'riyotganini yozadi** → AI mos shifokorni topadi, bo'sh vaqt taklif qiladi → bemor ism va telefonini aytib, tasdiqlaydi → qabul band bo'ladi va klinika panelida darhol ko'rinadi.

Asosiy g'oya: **sayt = AI**. Bosh sahifaning o'zi ChatGPT'ga o'xshash: katta savol va katta yozuv maydoni.

AI **tashxis qo'ymaydi va dori aytmaydi** — faqat yozadi. Bu cheklov saytda ham ko'rinib turishi shart.

---

## 2. Qaysi sahifalarni qilasiz

| # | Sahifa | URL | Muhimligi |
|---|---|---|---|
| 1 | **Klinika sayti (AI landing)** | `/k/<slug>/` | ⭐ ASOSIY |
| 2 | Shifokor va vaqtni o'zim tanlayman (forma) | `/k/<slug>/?usul=forma` | Muhim |
| 3 | Platforma bosh sahifasi (klinikalar ro'yxati) | `/` | O'rtacha |
| 4 | To'liq ekranli AI chat (alohida havola) | `/c/<slug>/chat/` | Ixtiyoriy (1-sahifa komponentini qayta ishlating) |

`<slug>` — klinikaning qisqa nomi (masalan `klinika-1`, `shifomed`). Uni URL'dan olasiz.

**Siz qilmaysiz:** klinika paneli (`/panel/`), platforma paneli (`/super/`), Telegram bot — bular xodimlar uchun va tayyor.

---

## 3. Sahifa 1 — Klinika sayti (AI landing) ⭐

Bu eng muhim sahifa. U **ikki holatda** bo'ladi.

### 3.1. "Landing" holati (suhbat hali boshlanmagan)

Yuqoridan pastga:

1. **Sarlavha (header)** — klinika brendi: logotip o'rnida nomning birinchi harfi, klinika nomi; o'ngda Telegram tugmasi (agar `telegram` bo'lsa) va registratura telefoni (`tel:` havola, agar `phone` bo'lsa). Platforma nomi ("Qabul AI") sarlavhada **bo'lmaydi** — bu klinikaning o'z sayti.
2. **Hero:**
   - kichik belgi: `AI yordamchi · 24/7 onlayn`
   - katta sarlavha: **`Qayeringiz bezovta qilyapti?`**
   - izoh: `O'z so'zingiz bilan yozing — mos shifokorni topib, bo'sh vaqtga o'zim yozib qo'yaman. Qo'ng'iroq va navbat shart emas.`
3. **Katta yozuv maydoni** (ChatGPT'dagidek, markazda) + yuborish tugmasi.
   - placeholder: `Masalan: ikki kundan beri boshim og'riyapti, ertaga kelsam bo'ladimi?`
4. **Tayyor variantlar (chip)** — bosilsa, matni darhol AI'ga yuboriladi:
   `Boshim og'riyapti` · `Tishim og'riyapti` · `Yuragim tez-tez uradi` · `Qornim og'riyapti` · `Bolam isitmalayapti` · `Umumiy ko'rikdan o'tmoqchiman`
5. **Ogohlantirish (majburiy):** `AI tashxis qo'ymaydi, faqat mos shifokorga yozadi. Shoshilinch holatda darhol 103.`
6. **Pastga aylantirganda — klinika haqida:**
   - "Qanday ishlaydi" — 3 qadam: *Shikoyatingizni yozing* → *AI shifokor va vaqt topadi* → *Tasdiqlang — tayyor*.
   - **"Shifokorlarimiz"** — kartalar: ism, mutaxassislik, ish kunlari va soatlari, bir qabul necha daqiqa. Kartadagi **"Shu shifokorga yozilish"** tugmasi AI'ga `"<mutaxassislik> <shifokor ismi> qabuliga yozilmoqchiman"` matnini yuborib, suhbatni boshlaydi.
   - Havola: `vaqtni o'zingiz tanlang` → `?usul=forma`.
   - Manzil, registratura telefoni, Telegram.
   - "Muhim" bloki: AI tashxis qo'ymaydi; ko'krak og'rig'i, nafas qisilishi, kuchli qon ketish, hushdan ketishda — 103.
7. **Footer:** klinika nomi va manzili, kichik "Qabul AI asosida".

### 3.2. "Suhbat" holati (birinchi xabar yuborilgandan keyin)

Sahifa **ChatGPT kabi to'liq ekranli chatga** o'tadi:

- Hero, chiplar, "klinika haqida" bo'limlari va footer **yashiriladi**.
- Xabarlar ro'yxati ekranni egallaydi; yozuv maydoni **pastda** turadi (telefonda klaviatura chiqqanda ham ko'rinsin).
- Yozuv maydoni placeholder'i qisqaradi: `Xabar yozing…`
- Sarlavhada **"Yangi suhbat"** tugmasi paydo bo'ladi (Telegram tugmasi yashiriladi).
- Bemor xabari — o'ngda; AI xabari — chapda (avatar bilan).

### 3.3. Chat xatti-harakati (shu tarzda bo'lishi shart)

| Narsa | Qanday ishlaydi |
|---|---|
| Yuborish | `Enter` — yuboradi; `Shift+Enter` — yangi qator. Maydon bo'sh bo'lsa tugma o'chiq. Maydon matnga qarab balandlashadi (max ~140px). |
| Kutish | AI javobi kelguncha **"yozmoqda…"** (uch nuqta animatsiyasi). Bu vaqtda yana yuborib bo'lmaydi. Javob 1–8 soniya kelishi mumkin. |
| Javob chiqishi | ChatGPT kabi **asta-sekin** (typewriter) chiqadi. ~1–1.5 soniyada tugasin. |
| Matn ko'rinishi | AI **oddiy matn** qaytaradi: qator ko'chishlari bor, ro'yxatlar `- ` bilan. Qator ko'chishlarini saqlang (`white-space: pre-wrap`). **Markdown/HTML sifatida render QILMANG** — faqat `textContent`. |
| Qabul band bo'ldi | Javobda `booking` kelsa (null emas) — AI xabaridan keyin alohida **yashil tasdiq kartasi**: `✓ Qabul band qilindi · #<booking_id>` va `<doctor> (<specialty>) — <date>, soat <time>`. |
| Tarix | Suhbat brauzerda saqlanadi — sahifa yangilansa ham qayta chiqadi (3.4-bo'lim). |
| Yangi suhbat | Tasdiq so'raladi: `Suhbatni yangidan boshlaysizmi? Yozilgan qabullaringiz bekor bo'lmaydi.` → yangi `user_id`, tarix tozalanadi, landing holatiga qaytadi. |
| Xatolik | Tarmoq xatosi: `Internet bilan aloqa yo'q. Qayta urinib ko'ring.` Backend xatosi: javobdagi `error` matnini ko'rsating. Hech narsa bo'lmasa: `Kechirasiz, texnik nosozlik. Birozdan keyin urinib ko'ring.` |

> ⚠️ **Sahifa ochilganda AI'ga avtomatik xabar YUBORMANG** (masalan "salom"). Har bir so'rov Gemini kvotasini sarflaydi. Salomlashuv va kirish matni frontendda statik turadi.

### 3.4. Brauzer xotirasi (localStorage)

Har klinika uchun alohida:

| Kalit | Qiymat |
|---|---|
| `qabul_ai_session_<slug>` | `user_id` — tasodifiy, **16–64 belgi**, faqat `A-Z a-z 0-9 _ -` (masalan `crypto.randomUUID()` dan `-` olib tashlangan). Birinchi kirishda yaratiladi. |
| `qabul_ai_history_<slug>` | ko'rsatish uchun tarix (JSON massiv, oxirgi ~80 ta): `{"role":"me"|"bot","text":"..."}` yoki `{"booking":{...}}` |

`localStorage` ishlamasa (ba'zi brauzer/rejimlarda xato beradi) — `try/catch` bilan o'rang va xotirada (o'zgaruvchida) saqlang, sahifa ishlashda davom etsin.

> Suhbatning **haqiqiy** tarixini backend saqlaydi (`user_id` bo'yicha). Frontend tarixi faqat ekranda ko'rsatish uchun. Shuning uchun `user_id` ni o'zgartirmang — aks holda AI oldingi gapni "unutadi".

### 3.5. Maxsus holatlar

| Holat | Qanday aniqlanadi | Nima ko'rsatiladi |
|---|---|---|
| Klinika xizmati to'xtatilgan (to'lov o'tgan yoki o'chirilgan) | `clinic.service_ok === false` | Chat **yo'q**. `Onlayn yozilish vaqtincha to'xtatilgan` + registratura telefoni |
| Shifokor yo'q | `specialties` bo'sh | `Hozircha onlayn qabul qiladigan shifokor yo'q` + telefon |
| Klinika topilmadi | API 404 | 404 sahifa |

---

## 4. Sahifa 2 — "O'zim tanlayman" (forma) — `/k/<slug>/?usul=forma`

AI'siz, tugmalar bilan yozilish. 3 qadam, bitta sahifada ketma-ket:

1. **Shifokor** — mutaxassislik tugmalari (bittasi bo'lsa — avtomatik tanlangan) → shifokor kartalari (ism, "bir qabul N daqiqa", ish kunlari va soatlari). Tanlangach qadam yopiladi, yonida tanlov va **"O'zgartirish"**.
2. **Kun va vaqt** — 14 kunlik gorizontal kalendar (har kunda: hafta kuni, sana, `N bo'sh` / `band` / `dam`; bo'sh vaqti yo'q yoki ishlamaydigan kun bosilmaydi). Birinchi bo'sh kun avtomatik tanlanadi. Pastda vaqt tugmalari (`09:00`, `09:20` ...).
3. **Ma'lumotlar** — tanlov xulosasi (`Mahmudjon (Terapevt) · 28-noyabr, shanba, soat 10:30 · 30 daqiqa`), **Ism va familiya**, **Telefon** (`+998 90 123 45 67`), izoh `Faqat ism va telefon so'raladi...`, tugma **"Qabulga yozilish"**.

Muvaffaqiyat oynasi: ✓ belgisi, `Siz qabulga yozildingiz`, Shifokor / Sana / Vaqt (daqiqa bilan) / Manzil / Qabul raqami / Registratura, **"O'zingiz bilan olib keling"** (hujjatlar ro'yxati), eslatma `Iltimos, 10 daqiqa oldin keling...`, tugma `Yana yozilish`.

Xatolar: API qaytargan `message` matnini forma tepasida ko'rsating. `slot_taken` yoki `slot_in_past` bo'lsa — 2-qadamga qaytib, vaqtlarni qayta yuklang.

Sahifa tepasida: `← AI yordamchi bilan yozilish` havolasi (`/k/<slug>/`).

---

## 5. Sahifa 3 — Platforma bosh sahifasi — `/`

- Hero: `Shifokor qabuliga navbatsiz, bir daqiqada yoziling`, 3 qadam.
- **Klinikalar** kartalari (`GET /api/public/clinics`): nomi, manzili, mutaxassisliklar, shifokorlar soni, tugmalar **"Qabulga yozilish"** (`/k/<slug>/`) va **"Telegram"** (agar bor bo'lsa). 3 tadan ko'p bo'lsa — qidiruv (nom/manzil/mutaxassislik).
- "Klinikangizni ulang" bloki (klinikalarni jalb qilish uchun) va `Xodimlar` → `/panel/login/` havolasi.

---

## 6. API (backend tayyor)

Hammasi JSON. Vaqt zonasi — Toshkent. Sana `YYYY-MM-DD`, vaqt `HH:MM`.

### 6.1. AI chat — `POST /api/chat`

So'rov:
```json
{ "clinic": "klinika-1", "channel": "web", "user_id": "a1b2c3...(16-64 belgi)", "text": "boshim og'riyapti" }
```
- `channel` har doim `"web"`. `text` — bo'sh emas, ko'pi bilan **1000 belgi**.
- CSRF token **kerak emas**.

Javob `200`:
```json
{ "reply": "Tushunarli, bosh og'rig'i... Ismingiz va telefon raqamingizni yozing.", "booking": null }
```
Qabul band bo'lgan javobda:
```json
{ "reply": "...", "booking": { "booking_id": 369, "doctor": "Mahmudjon", "specialty": "Terapevt", "date": "2026-12-01", "time": "10:00" } }
```
Xatolar: `{ "error": "matn" }` — `400` (bo'sh/uzun matn, noto'g'ri `user_id`), `404` (klinika yo'q), `429` (juda ko'p so'rov: daqiqasiga ~20). `error` matni o'zbekcha — shundayligicha ko'rsating.

> Javob AI'dan kelgani uchun **1–8 soniya** olishi mumkin. Timeout kamida 60 soniya bo'lsin.

### 6.1.1. Ovozli xabar — `POST /api/voice` (multipart/form-data)

Bemor gapiradi → backend Gemini bilan matnga o'giradi → odatdagi AI suhbat (6.1 bilan bir xil, bir xil `user_id` tarixi).

Maydonlar: `audio` (fayl), `clinic`, `channel` = `"web"`, `user_id`. CSRF kerak emas.
- Format: **`audio/wav` (16 kHz, mono, 16-bit) — tavsiya** (barcha brauzerlarda bir xil). Qabul qilinadi: wav, ogg, mp3, aac, m4a, flac. `audio/webm` **qabul qilinmaydi** (Gemini uni tushunmaydi) — `MediaRecorder` ning standart webm yozuvini yubormang.
- Hajm ≤ 4 MB (~1 daqiqa), tavsiya: 60 soniyada avtomatik to'xtatish.

Javob `200`:
```json
{ "transcript": "boshim og'riyapti, ertaga kelsam bo'ladimi", "reply": "...", "booking": null }
```
`transcript` bo'sh bo'lsa — nutq tushunilmagan, `reply` da "yana gapiring" degan matn bo'ladi. Xatolar 6.1 dagidek `{ "error": "..." }`.

UI talablari (hozirgi namunada bor, `_ai_chat_js.html`):
- Yozuv maydoni yonida **mikrofon** tugmasi: bosish → yozish boshlanadi (qizil, pulsatsiya, "Tinglayapman… gapiring", taymer, "Bekor"); yana bosish → yuboriladi. 0.8 soniyadan qisqa bo'lsa yubormang.
- Bemor xabari pufakchasi avval `🎤 Ovozli xabar…`, javob kelgach `🎤 <transcript>` ga almashadi.
- Mikrofonga ruxsat berilmasa/yo'q bo'lsa — tushunarli izoh, matn bilan yozish ishlashda davom etadi. `getUserMedia` faqat **HTTPS** yoki `localhost` da ishlaydi.
- **Ovozli javob** (karnay tugmasi): yoqilgan bo'lsa AI javobi `speechSynthesis` bilan o'qiladi. Ovoz tanlash: `uz` → `tr`/`kk`/`az` → `ru` (kirill matn uchun `ru`). Bemor birinchi marta mikrofonni ishlatganda avtomatik yoqiladi (agar o'zi o'chirmagan bo'lsa); holat `localStorage["qabul_ai_speak"]` da. Yangi xabar yoki yozish boshlanganda o'qish to'xtatiladi.
- Ko'p brauzerlarda o'zbek ovozi yo'q — o'zbekcha matnni boshqa tildagi ovoz o'qiydi (talaffuz mukammal emas). Backendda tabiiy ovoz (Gemini TTS) pullik tarifda qo'shiladi.

### 6.2. Klinikalar ro'yxati — `GET /api/public/clinics`
```json
{ "clinics": [ { "slug": "klinika-1", "name": "Birinchi klinika", "address": "...", "phone": "+998...",
                 "telegram": "https://t.me/hospital_doctorBot", "service_ok": true, "doctors": 1 } ] }
```
Faqat ishlayotgan (to'langan, faol, shifokori bor) klinikalar qaytadi. `telegram` `null` bo'lishi mumkin.

### 6.3. Klinika va shifokorlar — `GET /api/public/c/<slug>`
```json
{
  "clinic": { "slug": "klinika-1", "name": "Birinchi klinika", "address": "", "phone": "",
              "telegram": "https://t.me/hospital_doctorBot", "service_ok": true },
  "specialties": [
    { "id": 1, "name": "Terapevt",
      "docs": "- Pasport yoki ID karta\n- Oldingi tahlil natijalari (bo'lsa)",
      "doctors": [ { "id": 5, "name": "Mahmudjon", "slot_minutes": 30, "work": "09:00–17:00",
                     "days": "Du, Se, Ch, Pa, Ju, Sh" } ] }
  ]
}
```
`service_ok: false` bo'lsa `specialties` bo'sh keladi. `address`, `phone` bo'sh satr bo'lishi mumkin — u holda o'sha qatorni ko'rsatmang.

### 6.4. Shifokorning 14 kuni — `GET /api/public/c/<slug>/days?doctor=<id>`
```json
{ "doctor": "Mahmudjon",
  "days": [ { "date": "2026-11-28", "day": 28, "weekday": "shanba", "works": true,  "free": 13 },
            { "date": "2026-11-29", "day": 29, "weekday": "yakshanba", "works": false, "free": 0 } ] }
```
`works:false` — dam olish kuni; `free:0` va `works:true` — hammasi band.

### 6.5. Kunning bo'sh vaqtlari — `GET /api/public/c/<slug>/slots?doctor=<id>&date=YYYY-MM-DD`
```json
{ "date": "2026-11-28", "weekday": "shanba",
  "slots": [ { "slot_id": 1831, "time": "09:00", "minutes": 30 }, { "slot_id": 1832, "time": "09:30", "minutes": 30 } ] }
```

### 6.6. Yozilish (forma) — `POST /api/public/c/<slug>/book`
Sarlavha: `Content-Type: application/json`, **`X-CSRFToken: <csrftoken cookie qiymati>`** (6.7-ga qarang).
```json
{ "slot_id": 1831, "name": "Aliyev Vali", "phone": "90 123 45 67" }
```
Telefon istalgan ko'rinishda bo'lishi mumkin (`+998 90 123 45 67`, `901234567`, `998-90-...`) — backend tekshiradi.

Javob `200`:
```json
{ "ok": true, "booking": { "id": 368, "doctor": "Mahmudjon", "specialty": "Terapevt", "date": "2026-11-28",
  "weekday": "shanba", "time": "10:30", "minutes": 30, "address": "...", "phone": "+998...",
  "docs": "- Pasport yoki ID karta\n- ..." } }
```
Xato: `{ "ok": false, "error": "<kod>", "message": "<bemorga ko'rsatiladigan matn>" }` — **`message` ni ko'rsating**.

| `error` | HTTP | Ma'nosi |
|---|---|---|
| `slot_taken` | 409 | Vaqtni hozirgina boshqa bemor oldi → vaqtlarni qayta yuklang |
| `slot_in_past` | 400 | Vaqt o'tib ketgan → vaqtlarni qayta yuklang |
| `invalid_phone` / `invalid_name` | 400 | Maydon xatosi |
| `too_many` | 409 | Bu telefonda bu klinikada allaqachon 3 ta kelgusi qabul bor |
| `rate_limited` | 429 | Bitta IP'dan soatiga 10 tadan ko'p urinish |
| `service_stopped` | 403 | Klinika xizmati to'xtatilgan |
| `slot_not_found` | 404 | Slot yo'q yoki boshqa klinikaniki |

Barcha `/api/public/...` GET xatolari ham shu ko'rinishda (`ok`, `error`, `message`).

### 6.7. CSRF va qayerda ishlaydi (muhim)

Backend hozir frontend bilan **bitta domenda** (same-origin) ishlashga sozlangan:

- `/k/<slug>/` sahifasi ochilganda Django `csrftoken` cookie'sini o'rnatadi; forma uni `X-CSRFToken` sarlavhasida yuboradi.
- `/api/chat` va GET so'rovlarga CSRF kerak emas.

- SPA (React) uchun: **`GET /api/public/csrf`** → `{"ok": true}` va `csrftoken` cookie'sini o'rnatadi. Ilova ochilganda bir marta chaqiring, keyin `POST .../book` da `X-CSRFToken` sarlavhasiga cookie qiymatini qo'ying. So'rovlarda `credentials: "same-origin"` bo'lsin.

Ikki yo'l bor — ikkalasi ham ishlaydi:

**A) Django shablonlari** — tayyor HTML/CSS/JS ni shablonlarga joylaysiz (hozirgi fayllar 8-bo'limda). Eng oddiy yo'l.

**B) React (tavsiya, agar React bilsangiz)** — 6.8-bo'limga qarang.

### 6.8. React bilan qilish

**Stek:** Vite + React (+ TypeScript ixtiyoriy). **Next.js EMAS** — alohida Node server kerak bo'ladi, bizga kerak emas.

**Asosiy qoida — bitta domen:** React build qilingan fayllar (`dist/`) Django orqali beriladi. Shunda CORS kerak emas, cookie/CSRF o'z-o'zidan ishlaydi, deploy bitta.

Tuzilma (tavsiya):
```
hakaton/
  frontend/              # React loyiha (Vite)
    src/
      pages/ClinicLanding.tsx    # /k/:slug        (1-sahifa, AI landing)
      pages/ClinicForm.tsx       # /k/:slug?usul=forma
      pages/Home.tsx             # /
      components/AiChat.tsx      # chat (landing + to'liq ekran rejimi)
      api.ts                     # 6-bo'limdagi so'rovlar
    vite.config.ts
```

**Lokal ishlab chiqish** — Django `:8000` da, Vite `:5173` da; Vite `/api` ni Django'ga yo'naltiradi (CORS kerak emas):
```ts
// vite.config.ts
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { outDir: "dist" },
});
```

**CSRF bilan yozilish:**
```ts
await fetch("/api/public/csrf", { credentials: "same-origin" });          // ilova ochilganda
const token = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? "";
await fetch(`/api/public/c/${slug}/book`, {
  method: "POST", credentials: "same-origin",
  headers: { "Content-Type": "application/json", "X-CSRFToken": decodeURIComponent(token) },
  body: JSON.stringify({ slot_id, name, phone }),
});
```

**Production'ga ulash** (buni backend dasturchi qiladi, siz `npm run build` bilan `dist/` berasiz):
`/`, `/k/<slug>/`, `/c/<slug>/chat/` manzillari React `index.html` ini qaytaradi, `dist/assets/` statik fayl sifatida beriladi. `/api/...`, `/panel/...`, `/super/...`, `/admin/...` — Django'da qoladi.

**React'da ham shartlar o'zgarmaydi:** 3–5 va 7-bo'limlar (holatlar, localStorage kalitlari, typewriter, `textContent` — React'da oddiy `{text}` xavfsiz, **`dangerouslySetInnerHTML` ishlatmang**, sahifa ochilganda AI'ga so'rov yubormaslik, mobil).

**Testlar:** React qilinsa, `core/tests/test_public.py` dagi HTML tekshiruvlari (sahifa tuzilishi) eskiradi — backend dasturchi ularni API testlariga almashtiradi. API testlari o'zgarmaydi.

---

## 7. Majburiy qoidalar

1. **Xavfsizlik:** AI va API'dan kelgan matnni faqat `textContent` bilan chiqaring. `innerHTML` ga hech qachon qo'ymang (XSS).
2. **Tibbiy cheklov:** har sahifada ko'rinadigan joyda — "AI tashxis qo'ymaydi" va "Shoshilinch holatda 103".
3. **Ma'lumot:** bemordan faqat **ism va telefon** so'raladi. Boshqa maydon (yosh, manzil, kasallik) qo'shmang.
4. **Til:** o'zbek tili (lotin). Matnlar shu hujjatdagidek; ohangni saqlagan holda tahrir qilsangiz bo'ladi.
5. **Mobil birinchi:** ko'p bemor telefondan kiradi. 360–375px kenglikda gorizontal skroll bo'lmasin; kalendar o'z ichida suriladi; chatda yozuv maydoni pastda turadi (`100dvh`, `env(safe-area-inset-bottom)`).
6. **Qulaylik:** tugmalar ≥ 40px, klaviatura bilan ishlaydi, `aria-live` chat ro'yxatida, rasmlarda `alt`, kontrast yetarli.
7. **Tezlik:** og'ir freymvork/kutubxona shart emas. Sahifa tez ochilsin (sekin internetli telefonlar ham bor).
8. **AI'ni ortiqcha chaqirmang:** sahifa ochilishida, "typing" paytida yoki avtomatik — so'rov yubormang. Faqat bemor yuborganda.

---

## 8. Hozirgi fayllar (namuna, logikani shu yerdan oling — React qilsangiz ham)

| Fayl | Nima |
|---|---|
| `public/templates/public/clinic.html` | Klinika sayti — AI landing (1-sahifa) |
| `public/templates/public/_ai_chat_js.html` | Chat logikasi: localStorage, yuborish, typewriter, booking kartasi, landing ↔ chat holati |
| `public/templates/public/_ai_chat_css.html` | Chat uslublari |
| `public/templates/public/_ai_chat.html` | Quti / to'liq ekran chat komponenti |
| `public/templates/public/clinic_form.html` | "O'zim tanlayman" forma (2-sahifa) |
| `public/templates/public/home.html` | Platforma bosh sahifasi (3-sahifa) |
| `public/templates/public/base.html` | Umumiy karkas (`header`, `footer`, `content` bloklari) |
| `web/templates/chat.html` | To'liq ekranli chat (`/c/<slug>/chat/`) |
| `public/api.py`, `core/views.py` | API (o'zgartirmang; savol bo'lsa backend dasturchiga) |

Shablonlarda Django o'zgaruvchilari: `clinic` (`.name`, `.slug`, `.address`, `.phone`, `.telegram_bot_username`, `.service_ok`) va `catalog` (6.3 dagi `specialties` bilan bir xil tuzilma).

---

## 9. Lokal ishga tushirish

```powershell
cd C:\www\hakaton
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env          # GEMINI_API_KEY va GEMINI_MODEL ni backend dasturchidan oling
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py seed_demo     # "Demo klinika" (slug: demo) soxta ma'lumot bilan
.\.venv\Scripts\python manage.py runserver
```
Keyin: `http://127.0.0.1:8000/k/demo/`, `http://127.0.0.1:8000/k/demo/?usul=forma`, `http://127.0.0.1:8000/`.

Testlar (o'zgartirishdan keyin ishga tushiring, hammasi yashil bo'lishi kerak):
```powershell
.\.venv\Scripts\python -m pytest -q
```
> `core/tests/test_public.py` sahifalarda ayrim elementlarni tekshiradi (masalan `data-mode="landing"`, `id="aiLog"`, `Qayeringiz bezovta qilyapti?`). Tuzilishni o'zgartirsangiz va test yiqilsa — backend dasturchi bilan kelishib testni yangilang, testni o'chirib yubormang.

**Faqat soxta (test) ma'lumot** ishlating: bepul Gemini tarifida yozilgan matnlar Google tomonidan ishlatilishi mumkin.

---

## 10. Qabul qilish mezonlari (tayyor deyish uchun)

- [ ] `/k/<slug>/` landing: katta savol, katta yozuv maydoni, chiplar, ogohlantirish, pastda "Qanday ishlaydi", shifokorlar, aloqa.
- [ ] Birinchi xabardan keyin to'liq ekranli chat; "Yangi suhbat" landingga qaytaradi.
- [ ] "yozmoqda…", javobning asta chiqishi, `booking` kelganda yashil karta.
- [ ] Sahifa yangilansa suhbat saqlanadi; `localStorage` o'chiq bo'lsa ham sahifa ishlaydi.
- [ ] Shifokor kartasidagi tugma AI suhbatini shu shifokor bilan boshlaydi.
- [ ] `?usul=forma`: 3 qadam, 14 kunlik kalendar, vaqtlar, ism/telefon, muvaffaqiyat oynasi, `slot_taken` da vaqtlar qayta yuklanadi.
- [ ] `service_ok:false` va "shifokor yo'q" holatlari.
- [ ] 375px telefonda gorizontal skroll yo'q, chatda yozuv maydoni pastda.
- [ ] AI/API matnlari faqat `textContent` bilan; sahifa ochilganda AI'ga so'rov ketmaydi.
- [ ] Mikrofon: yozish holati, WAV yuborish, `🎤 transcript`, ruxsat yo'q holati; karnay — javobni ovozda o'qish.
- [ ] `pytest` — hammasi yashil.

Savollar bo'yicha: backend dasturchi bilan bog'laning (API o'zgarishi kerak bo'lsa — o'zingiz o'zgartirmang, so'rang).
