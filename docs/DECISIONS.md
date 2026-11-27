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
