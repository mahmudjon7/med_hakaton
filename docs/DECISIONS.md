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
