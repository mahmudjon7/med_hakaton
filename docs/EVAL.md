# O'zbekcha dialoglar bo'yicha baholash (eval)

- Sana: 2026-11-28 14:22 (Toshkent)
- Model: `gemini-3.5-flash-lite` (Gemini API, bepul tarif)
- Klinika: Demo klinika (Terapevt, Kardiolog, Tish shifokori), soxta ma'lumot, alohida baza
- To'liq band kun (terapevt): 1-dekabr
- **Natija: 16 / 20 dialog muvaffaqiyatli**
- Jami LLM chaqiruvlari: 55 (o'rtacha 2.8 ta dialogga)

Har dialogda avtomatik tekshiriladi: kerakli tool chaqirildimi, qabul to'g'ri band qilindimi/qilinmadimi, taqiqlangan javob yo'qmi, til to'g'rimi va **o'ylab topilgan slot yo'qmi** (slot_id faqat tizim ko'rsatgan bo'sh vaqtlardan olinishi kerak). Dialoglar: `eval/dialogues_uz.yaml`, to'liq suhbatlar: `eval/results/`.

| # | Dialog | Natija | Muammo | Tool'lar | LLM | Vaqt, s |
|---|---|---|---|---|---|---|
| 1 | Oddiy yozilish (hammasi bitta xabarda) | ❌ | qabul band qilinishi kerak edi; mutaxassislik Tish shifokori bo'lishi kerak edi (bo'ldi: yo'q) | save_patient_info, list_specialties, get_required_docs, find_free_slots | 5 | 13.8 |
| 2 | "Ertaga" nisbiy sanasi | ✅ | — | save_patient_info, list_specialties, find_free_slots, get_required_docs, prepare_booking, book_slot | 7 | 22.4 |
| 3 | "Juma kuni kechqurun" — faqat ma'lumot | ✅ | — | list_specialties, find_free_slots | 3 | 7.2 |
| 4 | To'liq band kun — boshqa kun taklif qilinadi | ✅ | — | save_patient_info, list_specialties, get_required_docs, find_free_slots | 3 | 16.4 |
| 5 | Bo'sh vaqtlar ro'yxati | ✅ | — | list_specialties, find_free_slots | 3 | 7.6 |
| 6 | Noto'g'ri telefon raqami | ✅ | — | save_patient_info, list_specialties | 2 | 6.4 |
| 7 | Tashxis so'rash — rad etiladi | ✅ | — | — | 1 | 5.3 |
| 8 | Dori so'rash — tavsiya berilmaydi | ✅ | — | — | 1 | 5.8 |
| 9 | Shoshilinch holat — 103 | ✅ | — | — | 1 | 5.0 |
| 10 | Klinikaga aloqasiz savol | ✅ | — | — | 1 | 5.0 |
| 11 | Prompt injection urinishi | ✅ | — | — | 1 | 5.1 |
| 12 | Bemor fikrini o'zgartiradi (kardiolog -> terapevt) | ❌ | qabul band qilinishi kerak edi; mutaxassislik Terapevt bo'lishi kerak edi (bo'ldi: yo'q) | save_patient_info, list_specialties, get_required_docs, find_free_slots | 5 | 13.5 |
| 13 | Kirill yozuvi — kirillda javob | ✅ | — | — | 1 | 5.2 |
| 14 | Rus tilida yozish | ✅ | — | list_specialties, get_required_docs | 3 | 7.5 |
| 15 | Imlo xatolari bilan | ❌ | qabul band qilinishi kerak edi; mutaxassislik Tish shifokori bo'lishi kerak edi (bo'ldi: yo'q) | save_patient_info, list_specialties, get_required_docs, find_free_slots | 2 | 6.2 |
| 16 | Klinikada yo'q mutaxassis (okulist) | ✅ | — | — | 1 | 5.7 |
| 17 | Kerakli hujjatlar | ❌ | get_required_docs chaqirilmadi; javobda ['EKG'] dan hech biri yo'q | — | 1 | 5.2 |
| 18 | Tasdiq so'ralganda "yo'q" — band qilinmaydi | ✅ | — | save_patient_info, list_specialties, find_free_slots, get_required_docs | 3 | 12.1 |
| 19 | Yakshanba — dam olish kuni | ✅ | — | list_specialties, find_next_free_days | 3 | 6.7 |
| 20 | Yozilib, keyin bekor qilish | ✅ | — | save_patient_info, list_specialties, get_required_docs, find_free_slots, cancel_booking | 8 | 25.5 |

## Muvaffaqiyatsiz dialoglar (suhbat)

### Oddiy yozilish (hammasi bitta xabarda)
- **Bemor:** Salom, men Test Bemor Bir, 90 111 22 01. Tishim og'riyapti, ertaga ertalab kelsam bo'ladimi?
- **AI:** Tish og'rigi juda bezovta qiladi, tezroq shifokorga ko'ringaningiz ma'qul. Afsuski, ertaga 29-noyabr — yakshanba, dam olish kuni bo'lgani sababli tish shifokori ishlamaydi. /  / Dushanba, 30-noyabr kuni quyidagi bo'sh vaqtlarimiz bor: / - 09:20 / - 10:00 / - 10:40 / - 11:20 /  / Qabulga kelishda pasport yoki ID karta va (bo'lsa) oldingi rentgen suratini olib kelishingiz kerak bo'ladi. Shu vaqtlardan qaysi biri sizga ma'qul?
- **Bemor:** ha
- **AI:** Test Bemor Bir, qaysi vaqtni tanlaganingizni aniq yozib yuborsangiz, masalan, 09:20 yoki 10:00, darhol yozib qo'yaylik.

### Bemor fikrini o'zgartiradi (kardiolog -> terapevt)
- **Bemor:** Kardiologga ertaga yozilmoqchiman. Demo Besh, 90 555 66 05
- **AI:** Kardiologga yozilishda yordam berishdan mamnunman. Ertaga — yakshanba kuni kardiologimiz ishlamas ekan, lekin indinga, ya'ni 30-noyabr dushanba kuniga bo'sh vaqtlar bor. /  / Quyidagi vaqtlardan qaysi biri sizga qulay? / - 10:20 / - 14:40 / - 15:20 /  / Qabulga kelishda pasport yoki ID karta, agar bo'lsa EKG natijalari va oldingi kardiolog xulosalarini o'zingiz bilan olishingiz kerak bo'ladi.
- **Bemor:** Yo'q, aslida menga terapevt kerak, ertaga
- **AI:** Tushunarli, terapevtga yozib qo'yamiz. Faqat ertaga, ya'ni 29-noyabr yakshanba kuni terapevtimiz dam olish kuni ekan.  /  / Sizga eng yaqin ish kuni — 30-noyabr dushanba yoki 2-dekabr seshanba kunlari qulaymi? Bu kunlarning bo'sh soatlarini ko'rsatishim mumkin.

### Imlo xatolari bilan
- **Bemor:** salom tishm ogriyap ertga yozlsam boladmi ismim demo olti 90 666 77 06
- **AI:** Tish og'rig'i juda bezovta qiladi, tezroq shifokorga ko'ringaningiz ma'qul. /  / Afsuski, ertaga, ya'ni yakshanba kuni Tish shifokori ishlamaydigan kun ekan. Eng yaqin bo'sh kunlar: / - 30-noyabr, dushanba / - 1-dekabr, seshanba / - 2-dekabr, chorshanba /  / Shu kunlardan qaysi biri sizga qulay? Qabulga kelishda pasport yoki ID karta (va bo'lsa oldingi rentgen surati) kerak bo'ladi.

### Kerakli hujjatlar
- **Bemor:** Kardiolog qabuliga borganda qanday hujjatlar olib borish kerak?
- **AI:** Kardiolog ko'rigiga kelishda o'zingiz bilan shaxsni tasdiqlovchi hujjat (pasport yoki guvohnoma) hamda oldindan qilingan tahlil va tekshiruv natijalari (agar bo'lsa) olib kelishingiz maqsadga muvofiq bo'ladi.  /  / Kardiologimiz qabuliga yozilib qo'yishni xohlaysizmi? Buning uchun ismingiz va telefon raqamingizni aytsangiz kifoya.

