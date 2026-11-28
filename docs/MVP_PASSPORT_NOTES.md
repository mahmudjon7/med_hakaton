# MVP pasporti uchun eslatmalar: AI vositalari reyestri

## Runtime (mahsulot ichida)

| Vosita | Model | Nima uchun |
|---|---|---|
| Google Gemini API (`google-genai` SDK) | `gemini-3.5-flash-lite` (asosiy, `GEMINI_MODEL`), `gemini-3.1-flash-lite` (zaxira, `GEMINI_FALLBACK_MODELS` — 429 kvotada) | Bemor matnini tushunish va tool chaqirish (function calling): mutaxassislik tanlash, bo'sh vaqt qidirish, band qilish so'rovi. Bo'sh vaqt, band qilish, sana, telefon tekshiruvi va yakuniy tasdiq — Python kodida, modelda emas. |

Model tanlovi (2026-11-27): kalit bilan mavjud modellar ro'yxatidan; `gemini-3.5-flash-lite` va `gemini-3.1-flash-lite` solishtirildi — ikkalasi to'g'ri tool chaqirdi, 3.5 tezroq (~1.4 s).

Sinab ko'rilib **voz kechilgan**: ovozli javob (Gemini TTS bepul tarifda yopiq — `limit: 0`; brauzerlarda o'zbek ovozi yo'q). Nutqni matnga o'girish (ruscha audio) aniq ishlagan, lekin mahsulotdan olib tashlangan (`docs/DECISIONS.md`).

Sifat: `eval/run_eval.py` — 20 ta o'zbekcha dialog (lotin, kirill, rus, imlo xatolari, tashxis/dori so'rash, shoshilinch holat, prompt injection) haqiqiy Gemini bilan; natija `docs/EVAL.md`. Birlik testlari (144 ta) Gemini'siz (mock).

## Ishlab chiqishda

| Vosita | Nima uchun |
|---|---|
| Claude Code (Anthropic, Claude Opus 5.5) | Loyiha arxitekturasi va kodi (Django modellari, jadval mantig'i, tool-loop, Telegram bot, klinika va super paneli, bemorlar sayti), testlar va eval, deploy fayllari, hujjat qoralamalari (README, DECISIONS, kanvas/pasport/ssenariy qoralamalari). Jamoa har bir bosqichni jonli sinadi va qarorlarni berdi. |

## Ma'lumotlar

- Faqat soxta test ma'lumotlar (`seed_demo`, `prepare_demo`). Bepul Gemini tarifida yuborilgan matnlar mahsulotni yaxshilashga ishlatilishi mumkin — haqiqiy bemor ma'lumoti yuborilmaydi.
- Statistik raqamlar (kanvas uchun): stat.uz (10 000 aholiga 28,6 shifokor, 2025), daryo.uz (hududlar bo'yicha bir shifokorga kishi soni, 2023).
