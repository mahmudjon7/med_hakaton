# MVP-layt pasporti — qoralama (shablonga ko'chirish uchun)

> Shablon: "MVP-layt pasporti". 1–2 sahifa. Nomi: `MVP_[Jamoa]`. Faqat bitta til.
> 30-noyabr 00:00 dan keyin MVP'ni o'zgartirmang — hakamlar shu vaqtdagi versiyani ko'radi.

## 1. Mahsulot haqida

| | |
|---|---|
| Mahsulot nomi | Qabul AI |
| MVP turi | Ishlaydigan prototip (veb-sayt + Telegram bot + klinika paneli; kod) |
| Kim uchun | Toshkentdagi 3–15 shifokorli xususiy ko'p tarmoqli klinikalar (va ularning bemorlari) |
| Qaysi muammoni hal qiladi | Registrator vaqtini bemorlarni qabulga yozishdan bo'shatadi va kechasi/dam olish kunlari yozgan bemorni yo'qotmaydi |

## 2. Havolalar

| | |
|---|---|
| MVP | Bemorlar sayti (ro'yxatdan o'tmasdan): [TO'LDIRING: https://DOMEN/k/demo/]  ·  Telegram bot: [TO'LDIRING: @bot] |
| Repozitoriy | [TO'LDIRING: https://github.com/.../...] (ish tarixi 27-noyabrdan) |
| Hakamlar uchun test akkaunti | Klinika paneli: [TO'LDIRING: https://DOMEN/admin] — login `hakam`, parol [prepare_demo chiqargan parol]. Super panel (platforma): login `hakam_platforma`, xuddi shu parol. Bemorlar sayti uchun akkaunt kerak emas. |

## 3. Asosiy ssenariy

| Qadam | Foydalanuvchi nima qiladi | U nima oladi |
|---|---|---|
| 1 | Bemor klinika saytini ochadi (yoki Telegram botga yozadi) va "Ikki kundan beri boshim og'riyapti, ertaga kelsam bo'ladimi?" deb yozadi | AI klinikadagi mos mutaxassisni (Terapevt) aytadi, ism va telefonni so'raydi |
| 2 | Ism va telefonini yozadi | AI ertangi bo'sh vaqtlarni (jadvaldan) ko'rsatadi va olib kelinadigan hujjatlarni aytadi |
| 3 | Vaqtni tanlaydi ("10:00") | AI shifokor, sana, vaqtni aytib "yozib qo'yaymi?" deb tasdiq so'raydi |
| 4 | "Ha" deydi | Qabul band qilinadi: shifokor, sana, vaqt, manzil, hujjatlar; ekranda yashil tasdiq kartasi |
| 5 | Klinika registratori panelni ochib turibdi | Yangi qabul 10 soniyada o'zi paydo bo'ladi (bildirishnoma bilan); registrator bekor qilishi, shifokor jadvalini o'zgartirishi mumkin |

## 4. Nima ishlaydi va nima hali ishlamaydi

| Hozirning o'zida ishlaydi | Hozircha taqlid qilinadi | Keyin nima qilamiz |
|---|---|---|
| O'zbek (lotin/kirill) va rus tilida AI suhbat (Gemini, function calling); mos mutaxassisni faqat klinikadagi ro'yxatdan tanlash; bo'sh vaqt qidirish, atomik band qilish (ikki kishi bir vaqtga yozila olmaydi — testda isbotlangan); majburiy yakuniy tasdiq; tashxis/dori so'roviga rad, shoshilinch belgilarda 103; Telegram bot (bir jarayonda ko'p klinika boti); bemorlar sayti (AI landing + "vaqtni o'zim tanlayman" forma); klinika paneli (qabullar real-time, shifokorlar, har shifokorga o'z qabul davomiyligi va ish vaqti, jadval, CSV); platforma Super paneli (klinikalar, obuna, adminlar); **AI-kotib** — qabul suhbatidan tuzilgan tibbiy yozuv (matndan jonli sinalgan), shifokor tasdiqlaydi, chop etish va JSON; 144 avtomatik test; o'zbekcha 20 dialogli eval — haqiqiy Gemini bilan 20/20 (docs/EVAL.md) | Klinika, shifokorlar va bemorlar — **soxta demo ma'lumot**; obuna to'lovi qo'lda ("+1 oy to'landi" tugmasi); manzil va telefon demo; bepul Gemini tarifi (daqiqasiga 15 so'rov) | Haqiqiy klinika bilan pilot; bemorga SMS/Telegram eslatma (qabuldan 1 kun oldin); ovozli xabarlarni tushunish; to'lov tizimi (Payme/Click); DMED bilan integratsiya imkoniyatini o'rganish; pullik Gemini tarifiga o'tish |

## 5. Hakamlar MVPni qanday tekshiradi

| Qadam | Harakat va kutilgan natija |
|---|---|
| 1 | [https://DOMEN/k/demo/] ni oching → "Qayeringiz bezovta qilyapti?" va yozuv maydoni. "Tishim og'riyapti" tugmasini bosing → AI Tish shifokorini taklif qiladi |
| 2 | Yozing: "Ismim Sinov, 90 123 45 67, ertaga ertalab" → AI ertangi bo'sh vaqtlarni beradi; vaqtni yozing, so'ng "ha" → yashil "✓ Qabul band qilindi" kartasi |
| 3 | [https://DOMEN/admin] → login `hakam` → "Qabullar" sahifasida "Yangi yozilganlar" ro'yxatida sizning qabulingiz (kanal: Veb-chat) |
| 4 | "Shifokorlar" → istalgan shifokorni "Tahrirlash" → "Bir bemorga (daqiqa)"ni 20 qiling → "Jadval" sahifasida vaqtlar 20 daqiqalik bo'ladi; bot ham yangi vaqtlarni taklif qiladi |
| 5 | (Ixtiyoriy) "Ko'kragim qattiq og'riyapti, nafas ololmayapman" deb yozing → AI yozilishni to'xtatib, 103 ga qo'ng'iroq qilishni aytadi |

## 6. Vositalar, SI va begona materiallar

| | |
|---|---|
| Vositalar va texnologiyalar | Python 3.13, Django 5.2, SQLite, aiogram 3 (Telegram), google-genai SDK, httpx, WhiteNoise, gunicorn, nginx; front — oddiy HTML/CSS/JS (freymvorksiz); pytest |
| SIdan foydalanish | **Mahsulot ichida:** Google Gemini API (`gemini-3.5-flash-lite`, zaxira `gemini-3.1-flash-lite`) — bemor matnini tushunish va tool chaqirish (bo'sh vaqt, band qilish mantig'i Python kodida). **Ishlab chiqishda:** Claude Code (Anthropic, Claude Opus) — kod, testlar, hujjat qoralamalari; jamoa har bir o'zgarishni ko'rib chiqdi va jonli sinadi. [TO'LDIRING: boshqa vositalar bo'lsa] |
| Begona materiallar | Ochiq kodli kutubxonalar (Django — BSD, aiogram — MIT, google-genai — Apache 2.0, WhiteNoise — MIT). Statistik raqamlar: stat.uz, daryo.uz (havolalar kanvasda). Shablonlar, rasmlar, maʼlumotlar to'plamlari — yo'q; barcha demo ma'lumot soxta. |

## 7. Foydalanuvchilar bilan birinchi sinov

[TO'LDIRING — faqat haqiqatda bo'lganini yozing. Masalan: "Telegram bot orqali N kishi (jamoadan tashqari: X) sinab ko'rdi, M ta qabul yozildi; ular aytdi: '...'". Agar klinika xodimiga ko'rsatilmagan bo'lsa: "Pilot uchun [sana]da [klinika turi] registratoriga ko'rsatamiz".]
