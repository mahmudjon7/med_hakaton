# Qabul AI — xususiy klinikalar uchun o'zbek tilidagi AI platforma

**Bemor uchun:** shikoyatini o'z so'zi bilan yozadi («tishim og'riyapti, Chilonzorda turaman») yoki joylashuvini
yuboradi — AI eng yaqin hamkor klinikani va mos shifokorni topadi, bo'sh vaqtni ko'rsatadi va qabulga yozadi.

**Shifokor uchun (AI-kotib):** qabul suhbatini yozib oladi yoki klinika botiga audio yuboradi — AI shikoyat,
ko'rsatkichlar, tashxis (MKB-10 taklifi) va dorilarni ajratib, tayyor tibbiy yozuv, **Excel** va **JSON** beradi.

> Zakovat Hackaton, «Sog'liq» yo'nalishi. MVP — **barcha klinika va bemor ma'lumotlari soxta (demo)**.
> AI tashxis qo'ymaydi va dori tavsiya qilmaydi; shoshilinch belgilarda 103 ga yo'naltiradi.

## 🎨 Frontend dizayn topshirig'i (frontend dasturchi uchun)

> Quyidagi matnni to'liq o'qing — bu sizning topshirig'ingiz (AI yordamchidan foydalansangiz, shu bo'limni unga prompt sifatida bering).

**Vazifa:** Qabul AI'ning barcha ekranlarini zamonaviy, toza va **juda chiroyli** qilish — tibbiy mahsulotga mos:
ishonchli, tinch, tez o'qiladigan. Funksionallik tayyor va testlangan — siz faqat **ko'rinish** (HTML tuzilishi, CSS,
kichik UI JavaScript) ustida ishlaysiz. Backend mantiqiga (Python) tegmang.

### Kimlar ishlatadi
- **Shifokor** — kompyuterda (DMED yonida) va telefonda; vaqti kam, bir qo'l bilan, tez.
- **Klinika admini** — asosan kompyuterda, ba'zan telefonda.
- **103 brigadasi** — faqat telefonda, ko'chada, shoshilinch holatda: katta tugmalar, yuqori kontrast, kam matn.
- Til: o'zbek (lotin). Ba'zi maydon nomlari ruscha (DMED'dan) — bu normal.

### Ekranlar (hammasi bitta Django loyihasida, `python manage.py runserver` → http://127.0.0.1:8000)
| Ekran | Manzil | Fayl |
|---|---|---|
| Klinika/shifokor paneli (asosiy shablon, menyu) | `/panel/` | `panel/templates/panel/base.html` |
| Qabullar | `/panel/` | `panel/templates/panel/dashboard.html`, `_live.html` |
| AI-kotib yozuvlari, bitta yozuv, chop etish | `/panel/notes/` | `notes.html`, `note.html`, `note_print.html` |
| 🤖 AI kunlik hisobot (ovozli o'qish, savol) | `/panel/kunlik/` | `daily.html` |
| 📊 Oylik hisobot | `/panel/hisobot/` | `report.html` |
| 🧩 Chrome kengaytmasi: yuklab olish + kirish kaliti | `/panel/kengaytma/` | `extension.html` |
| 📱 Telefonga o'rnatish (QR kod) | `/panel/telefon/` | `phone.html` |
| Telefonda QR'dan keyingi «Ilovani o'rnatish» sahifasi | `/m/` | `mobile_install.html` |
| Shifokorlar, jadval, mutaxassisliklar, kirish huquqi | `/panel/doctors/` … | `doctors.html`, `doctor_*.html`, `specialt*.html`, `_form.html` |
| Panelga kirish | `/panel/login/` | `login.html` |
| **103 mobil ilova** (kirish, chaqiruvlar, yangi chaqiruv, karta + ovoz yozish, hisobot) | `/103/` | `ambulance/templates/ambulance/*.html` |
| **Chrome kengaytmasi** yon paneli (360–420px kenglik) | — | `desktop/extension/panel.html`, `panel.css` |
| Platforma egasi paneli | `/super/` | `superpanel/templates/superpanel/*.html` |
| Bemorlar sayti, AI chat, maxfiylik | `/`, `/ai/`, `/maxfiylik/` | `public/templates/public/*.html` |

Desktop Windows dasturi (`desktop/src/*.cs`, WinForms) — **bu topshiriqqa kirmaydi**.

### Dizayn talablari
1. **Yagona dizayn tizimi:** ranglar, shrift o'lchamlari, bo'shliqlar, burchak radiuslari, soyalar — CSS o'zgaruvchilarida
   (`:root { --... }`). Panel asosiy rangi — yashil-feruza (`#0f7b6c` atrofida), 103 — qizil (`#b3261e` atrofida),
   kengaytma — ko'k. Aniqroq va chiroyliroq variant taklif qilishingiz mumkin, lekin uchalasi bir oilaga o'xshasin.
2. **Mobil birinchi:** har sahifa 360px kenglikda chiroyli; 768px va 1280px+ da ham. Panel jadvallari telefonda karta
   ko'rinishiga o'tsin (hozir yonga suriladi). Telefonda pastki menyu (103 ilovadagidek) panelga ham kerak.
3. **Tugmalar:** telefonda kamida 44px balandlik; asosiy amal bitta va aniq ko'rinsin («Ovoz yozish», «Kalit olish»,
   «Kartani yopish»). Ovoz yozilayotganini aniq ko'rsating (pulsatsiya, taymer).
4. **Holatlar:** yuklanmoqda / bo'sh ro'yxat / xato / muvaffaqiyat — har birining chiroyli ko'rinishi bo'lsin.
5. **Qulaylik:** kontrast WCAG AA, `:focus-visible` ko'rinadi, ikonkalar yonida matn bor, `prefers-reduced-motion` hurmat qilinadi.
6. **Tezlik:** og'ir freymvork yo'q (React/Tailwind build yo'q). Oddiy CSS (+ kerak bo'lsa kichik vanilla JS).
   Shrift: tizim shrifti yoki bitta veb-shrift (masalan Inter) — lekin kengaytma ichida tashqi CDN **mumkin emas**
   (Chrome Web Store qoidasi), hamma narsa paket ichida.
7. **Ikonkalar:** emoji o'rniga bir xil uslubdagi SVG ikonkalar (inline SVG yoki bitta sprite) — ixtiyoriy, lekin tavsiya.
8. Ilova ikonkalari (`core/services/icons.py`) va kengaytma ikonkalari (`desktop/extension/icons/`) ni ham chiroyliroq
   qilishingiz mumkin (PNG, o'lchamlari saqlansin: 16/32/48/128 va 180/192/512).

### Tegmaslik kerak (aks holda ishlamay qoladi)
- **`id` va `name` atributlari**, `{% url %}`, `{% csrf_token %}`, forma `action`/`method` — JavaScript va backend shularga bog'langan.
  Masalan kengaytmada: `login`, `work`, `key`, `btnLogin`, `btnPw`, `user`, `pass`, `server`, `privacy`, `btnRec`, `recHint`,
  `notes`, `btnNotes`, `summary`, `noteState`, `btnScan`, `plan`, `msg`, `docName`, `docMeta`, `logout`, `file`, `btnDemo`.
  103 kartasida: `rec`, `recHint`, `recMsg`, `outcome`, `hospBox`, `card`. Kunlik hisobotda: `say`, `stop`, `text`, `ask`, `q`, `answer`.
- `hidden` atributi orqali yashirish ishlatiladi: CSS'da `[hidden] { display:none !important; }` qoidasi saqlansin.
- Django shablon mantiqi (`{% if %}`, `{% for %}`, o'zgaruvchilar) — ko'chirishingiz mumkin, o'chirmang.
- `desktop/extension/manifest.json` dagi ruxsatlar va `panel.js` ichidagi `DEFAULT_SERVER` qatori.
- Python fayllar (`*.py`) — faqat ko'rinish uchun zarur bo'lsa va kelishib.

### Ishga tushirish va sinash
```bash
pip install -r requirements.txt && cp .env.example .env     # GEMINI kaliti bo'lmasa ham ko'rinish ishlaydi
python manage.py migrate
python manage.py prepare_demo --owner                       # hakam / hakam_shifokor / hakam_platforma (parol chiqadi)
python manage.py runserver
```
- 103 ilovani ko'rish: `hakam_platforma` bilan `/super/` → klinika qo'shing, **Turi = «103 — tez tibbiy yordam stansiyasi»**,
  unga shifokor qo'shing → panelda «🧩 Kengaytma» → «Kalit olish» → telefon (yoki brauzer mobil rejimi) `/103/kirish/` → kalit.
- Kengaytma: panel → «🧩 Kengaytma» → zip'ni yuklab oling → `chrome://extensions` → Developer mode → Load unpacked.
  Sinov forma: `desktop/sinov_forma.html`.
- Har o'zgarishdan keyin: `pytest` (hammasi yashil bo'lishi shart) va Chrome DevTools'da 360px / 768px / 1280px.

### Topshirish
- Alohida branch: `design/yangi-dizayn` → GitHub'da Pull Request (main'ga to'g'ridan-to'g'ri push qilmang).
- PR'da: oldin/keyin skrinshotlar (telefon va kompyuter), har ekran uchun; nimani o'zgartirganingiz ro'yxati.
- `pytest` yashil. Biz PR'ni tekshirib, keyin birlashtiramiz.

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
| **Shifokor (DMED)** | Chrome kengaytmasi: paneldan olingan kalit bilan kiradi, qabulni yozadi, DMED formasini to'ldiradi | `/panel/kengaytma/` |
| **Shifokor (telefon)** | Paneldagi QR kodni skanerlab ilovani o'rnatadi; 🤖 AI kunlik hisobot | `/panel/telefon/`, `/panel/kunlik/` |
| **103 brigadasi** | Mobil ilova: chaqiruv kartasi ovozdan, natija, kunlik hisobot | `/103/` |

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
