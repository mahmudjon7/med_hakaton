# Qarorlar va holat jurnali

## Qarorlar
- Django loyiha repo ildizida (`manage.py`, `config/`, `core/`), README'dagi buyruqlar ildizdan ishlashi uchun.
- Python 3.13 (3.14 ham o'rnatilgan, lekin kutubxonalar moslik xavfi kamroq bo'lsin).
- `Booking.slot` — OneToOne o'rniga FK + `UniqueConstraint(slot, status=active)`: bekor qilingan slotni qayta band qilish mumkin, bitta slotda bir vaqtda faqat bitta faol yozuv.
- `seed_demo` qayta ishga tushirilsa, barcha slot va booking'larni o'chirib qaytadan yaratadi (faqat demo DB uchun). Terapevt uchun 3-ish kuni to'liq band.

## Holat
- **M0** (2026-11-27): modellar, admin (filtr, qidiruv, CSV eksport), `seed_demo` ishlaydi.
- SQLite: `timeout=20`, `transaction_mode=IMMEDIATE` (parallel yozuvlar kutadi). Test bazasi faylda (`test_db.sqlite3`), chunki xotiradagi shared-cache bazada oqimlar `table is locked` beradi — parallel band qilish testi haqiqiy oqimlar bilan.
- **M1** (2026-11-27): `scheduling.py` + 32 test yashil, jumladan 8 oqimli parallel band qilish testi (faqat 1 tasi muvaffaqiyatli).
- `find_free_slots` tool'i ixtiyoriy `time` oladi va `requested_time.free/nearest`, `day_status` (many_free/some_free/full/past/not_working_day), to'liq band kunda `next_free_days` qaytaradi — "band bo'lsa eng yaqinini taklif qil" mantig'i kodda, modelda emas.
- `book_slot` kanali modeldan emas, so'rov kontekstidan olinadi.
- Funksiya javoblari Gemini'ga `role="user"` Content sifatida, DB'da `role="tool"` bilan saqlanadi; `thought_signature` saqlanishi uchun model javobi to'liq (`model_dump(mode="json")`) yoziladi.
- Veb `user_id` kamida 16 belgili tasodifiy ID bo'lishi shart (boshqaning tarixini taxmin qilib bo'lmasin); telegram kanali `X-Bot-Secret` bilan.
- **M2** (2026-11-27): tools/llm/chat/`/api/chat` yozildi, Gemini mock bilan 58 test yashil. Haqiqiy Gemini bilan curl sinovi hali QILINMAGAN (GEMINI_API_KEY yo'q).
- **M3/M4 kodi** (2026-11-27): `bot/main.py` (aiogram 3, matn -> backend; ovoz hozircha "yozib yuboring") va `/chat/` sahifasi (localStorage + xotira zaxirasi) yozildi. 60 test yashil. Haqiqiy Telegram token va Gemini kaliti bilan jonli sinov hali QILINMAGAN.
- Model: `gemini-3.5-flash-lite` — kalitda mavjud modellar ro'yxatidan tanlandi; `gemini-3.1-flash-lite` bilan solishtirildi (ikkalasi to'g'ri tool chaqirdi, 3.5 tezroq, ~1.4 s). `gemini-2.5-flash-lite` bu kalitda 404.
- **Tasdiq kodda majburiy:** jonli sinovda model bemor vaqtni aytgan zahoti tasdiqsiz band qildi (#180). Endi `prepare_booking` slotni `Conversation.pending_slot_id` ga yozadi; `book_slot` faqat shu slot uchun va faqat bemorning KEYINGI xabaridan keyin bajariladi, aks holda `confirmation_required`.
- Prompt: ichki id ko'rsatilmaydi, markdown yo'q (Telegram), "aka/opa" taxmin qilinmaydi.
- **Jonli sinov** (2026-11-27, 64 test yashil): curl bilan to'liq oqim (booking #179); to'liq band kun -> keyingi kunlar; band vaqt -> eng yaqin vaqtlar; dori so'rash; shoshilinch holat (103); prompt injection; aloqasiz savol — hammasi to'g'ri. Veb-chatda tasdiq bilan yozilish (#181) va sahifa yangilanganda tarix saqlanishi tekshirildi. Telegram bot polling'da ishga tushdi; botdagi suhbat hali sinalmagan.
- **Klinika paneli** (2026-11-27): `/panel/` (alohida `panel` ilova, faqat `is_staff`). Qabullar kuni bo'yicha (bekor qilish, CSV), shifokorlar (qo'shish, tahrirlash, olib tashlash), shifokor jadvali (14 kun, vaqtni yopish/ochish), mutaxassisliklar.
- **Har shifokorga o'z jadvali:** `Doctor.slot_minutes` (bir bemorga daqiqa), ish soati, tushlik, ish kunlari. `Slot.duration_minutes` saqlanadi. `generate_slots` keyingi 14 kunni qayta tuzadi: band slotlarga tegmaydi, yangi vaqtlar band vaqt bilan kesishmaydi, bekor qilingan tarixi bor eski slot o'chirilmay `off` bo'ladi. Sabab: masalan, shifokor bemorga 20 daqiqa sarflasa, 30–60 daqiqalik qat'iy jadval uning vaqtini yo'qotadi.
- Shifokorni "olib tashlash": qabul tarixi bo'lsa — o'chirilmaydi, faolsiz qilinadi (bo'sh vaqtlari olib tashlanadi, yozilgan bemorlar saqlanadi, panel ogohlantiradi); tarixi yo'q bo'lsa — butunlay o'chiriladi.
- Lokal demo xodim `demo_admin`, paroli faqat `.env` da (`PANEL_DEMO_PASSWORD`), repoga tushmaydi.
- 87 test yashil. Brauzerda tekshirildi: kirish, qabullar sahifasi, terapevtni 30 -> 20 daqiqaga o'tkazish (bot 10:20 ni taklif qildi), yangi shifokor qo'shish (15 daqiqa, jumasiz) va o'chirish.
- **Xato (2026-11-27): `seed_demo` qayta ishga tushirilganda bot orqali qilingan haqiqiy qabul (#182) o'chib ketdi.** Endi bazada suhbatlar bo'lsa `seed_demo` rad etadi; `--force` faqat ongli ravishda.
- **Xato: bot telefonni "unutdi"** — tarix limiti tool xabarlarini ham sanardi, 3 daqiqalik suhbatda telefon xabari tushib qolib, model `Ad6145252` ni telefon deb oldi. Endi: (1) limit faqat matnli xabarlarni sanaydi; (2) `Conversation.patient_name/patient_phone` — telefon matndan kod bilan ajratiladi (`+998` normalizatsiya), ism/telefon `save_patient_info` va `prepare_booking` orqali saqlanadi va har so'rovda promptga "BEMOR MA'LUMOTI" sifatida qo'shiladi.
- **Xato: "16-dekabrda bo'sh joy yo'q"** — jadval faqat 14 kunga tuzilgan edi. Endi `Doctor.schedule_until`; bot yoki panel uzoqroq kunni so'rasa, jadval o'zi tuziladi (kun o'tishi bilan ham). 60 kundan uzoq sana — `too_far`.
- **Gemini bepul tarifi: 15 so'rov/daqiqa/model** (jonli sinovda 429). `GEMINI_FALLBACK_MODELS=gemini-3.1-flash-lite`: 429 bo'lsa darhol keyingi modelga o'tiladi. Xato bilan tugagan turn tarixdan o'chiriladi (aks holda ikki "ha" ketma-ket qolib, model chalkashdi). Demo/pilot uchun pullik tarif tavsiya etiladi.
- **Panel jonli yangilanadi:** `/panel/live/` har 10 soniyada so'raladi; qabul qo'shilsa/bekor qilinsa sahifa o'zi yangilanadi, yangi qator yashil bilan ajratiladi. Jonli tekshirildi: bot orqali #362 yozilganda ochiq panel 10 soniya ichida o'zi yangilandi.
- 99 test yashil.
- **Panelda bot qabullari "ko'rinmadi"** (2026-11-27): qabullar saqlanayotgan edi, lekin panel faqat tanlangan kunni (standart: bugun) ko'rsatardi. Endi tepada sanadan qat'i nazar "Yangi yozilganlar" (oxirgi 8 ta), "bugun yozilganlar" soni, yangi qabulda toast va tab sarlavhasida `(N)`.
- **Demo ma'lumot o'chirildi** foydalanuvchi so'rovi bilan: 3 ta `(demo)` shifokor, 602 slot, 94 qabul (5 tasi bot/veb sinov qabullari), ishlatilmagan demo mutaxassisliklar. Avval zaxira: `backups/db_before_demo_delete_20261127_211755.sqlite3` (repoda emas). Foydalanuvchi qo'shgan shifokor "Mahmudjon" saqlandi.
- **Mutaxassislik erkin yoziladi:** shifokor formasida `specialty_name` (datalist bilan takliflar); mavjud nom katta-kichik harfsiz mos kelsa o'sha olinadi, bo'lmasa yangi mutaxassislik standart hujjat bilan yaratiladi. Bot faqat faol shifokori bor mutaxassisliklarni taklif qiladi.
- `/` -> `/panel/` yo'naltirish. 103 test yashil.
- **Ko'p klinikali platforma (multi-tenant)** (2026-11-27): `Clinic` (nomi, slug, manzil, telefon, faol, `paid_until`, oylik narx, Telegram token/username) va `ClinicStaff` (klinika admini). `Specialty` va `Conversation` klinikaga bog'langan; shifokor/slot/qabul klinikasi mutaxassislik orqali aniqlanadi. Mavjud ma'lumot "Birinchi klinika" (`klinika-1`) ga ko'chirildi, .env dagi bot tokeni shu klinikaga yozildi. Migratsiyadan oldin zaxira: `backups/db_before_multitenant_*.sqlite3`.
- Izolyatsiya kodda: tool'lar `ctx["clinic"]` bilan filtrlaydi (boshqa klinika sloti -> `slot_not_found`), panel har queryset'ni `request.clinic` bilan filtrlaydi (boshqa klinika ID si -> 404), telefon bo'yicha bekor qilish ham klinika ichida. Testlar: `core/tests/test_multitenant.py`.
- Klinika to'xtatilsa yoki `paid_until` o'tsa: bot AI chaqirmaydi, "xizmat vaqtincha to'xtatilgan" + registratura telefoni; panelda qizil ogohlantirish, 5 kun qolganda sariq.
- **Super panel** `/super/` (faqat superuser): klinikalar ro'yxati (holat, to'langan sana, shifokorlar, oylik qabullar, bot), oylik tushum, "+1 oy to'landi", to'xtatish/yoqish, klinika + admin yaratish (parol bir marta ko'rsatiladi), admin parolini yangilash/o'chirish, "Panelga kirish" (sessiyada tanlangan klinika). Token saqlashda Telegram `getMe` bilan tekshiriladi va takror tokenga ruxsat yo'q.
- Klinika adminlari `is_staff` EMAS — Django admin faqat superuser uchun (u yerda barcha klinikalar ko'rinadi).
- **Bitta bot jarayoni — ko'p bot:** `bot/main.py` har 60 s `/api/bots` (X-Bot-Secret) dan tokenlarni oladi, o'zgarsa qayta ulanadi; yaroqsiz token boshqalarni to'xtatmaydi; polling yiqilsa qayta ishga tushadi. Veb-chat: `/c/<slug>/chat/`.
- Ma'lum cheklov: bot tokenlari DB da ochiq matnda saqlanadi (MVP); production uchun shifrlash kerak.
- 120 test yashil. Brauzerda: super panelga kirish, klinika+admin yaratish, klinika paneliga kirish (boshqa klinika shifokori ko'rinmadi). Bot jarayoni `@hospital_doctorBot` ni `klinika-1` ga uladi.
- **Bemorlar sayti** (2026-11-27): `/` — klinikalar ro'yxati (faqat faol, obunasi o'tmagan, shifokori bor), `/k/<slug>/` — 3 qadamli yozilish (shifokor -> 14 kunlik kalendar va bo'sh vaqtlar -> ism/telefon). Freymvorksiz HTML/JS, mobil uchun moslangan.
- **Ochiq API** `/api/public/...`: `clinics`, `c/<slug>`, `c/<slug>/days?doctor=`, `c/<slug>/slots?doctor=&date=`, `POST c/<slug>/book`. Boshqa bemorlarning ismi/telefoni chiqmaydi (testda tekshirilgan). Yozilish `scheduling.book_slot` orqali (atomik), boshqa klinika sloti -> 404, to'xtatilgan klinika -> 403.
- Saytdan yozilish himoyasi: CSRF (sahifa cookie beradi), IP bo'yicha soatiga 10 ta, bitta telefonga klinikada ko'pi bilan 3 ta kelgusi qabul. Saytda tasdiq — bemorning o'zi "Qabulga yozilish" tugmasini bosishi.
- Yangi kanal `site` ("Veb-sayt"); AI veb-chat endi "Veb-chat (AI)" deb ko'rsatiladi. Panel bosh sahifasi `/panel/`, `/` endi bemorlar sayti.
- 132 test yashil. Brauzerda: bosh sahifa, klinika sahifasi, saytdan yozilish (#368, kanal "Veb-sayt"; sinovdan keyin o'chirildi), telefon o'lchami (375 px) — gorizontal toshish yo'q.
