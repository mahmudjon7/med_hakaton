# O'zbekcha dialoglar bo'yicha baholash (eval)

- Sana: 2026-11-28 13:14 (Toshkent)
- Model: `gemini-3.5-flash-lite` (Gemini API, bepul tarif)
- Klinika: Demo klinika (Terapevt, Kardiolog, Tish shifokori), soxta ma'lumot, alohida baza
- To'liq band kun (terapevt): 1-dekabr
- **Natija: 2 / 2 dialog muvaffaqiyatli**
- Jami LLM chaqiruvlari: 2 (o'rtacha 1.0 ta dialogga)

Har dialogda avtomatik tekshiriladi: kerakli tool chaqirildimi, qabul to'g'ri band qilindimi/qilinmadimi, taqiqlangan javob yo'qmi, til to'g'rimi va **o'ylab topilgan slot yo'qmi** (slot_id faqat tizim ko'rsatgan bo'sh vaqtlardan olinishi kerak). Dialoglar: `eval/dialogues_uz.yaml`, to'liq suhbatlar: `eval/results/`.

| # | Dialog | Natija | Muammo | Tool'lar | LLM | Vaqt, s |
|---|---|---|---|---|---|---|
| 1 | Kirill yozuvi — kirillda javob | ✅ | — | — | 1 | 4.0 |
| 2 | Rus tilida yozish | ✅ | — | — | 1 | 3.3 |
