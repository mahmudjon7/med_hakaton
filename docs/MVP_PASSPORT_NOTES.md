# MVP pasporti uchun eslatmalar: AI vositalari reyestri

## Runtime (mahsulot ichida)
| Vosita | Model | Nima uchun |
|---|---|---|
| Google Gemini API (`google-genai` SDK) | `GEMINI_MODEL` env orqali (aniq nom hali tanlanmagan — AI Studio'dan Flash-Lite sinfi) | Bemor matnini tushunish va tool chaqirish (function calling). Bo'sh vaqt, band qilish, sana va telefon tekshiruvi Python kodida, modelda emas. |

Holat (2026-11-27): haqiqiy Gemini API bilan hali sinov o'tkazilmagan; testlar mock model bilan.

## Ishlab chiqishda
| Vosita | Nima uchun |
|---|---|
| Claude Code (Anthropic, Claude Opus 5.5) | Loyiha tuzilmasi, Django modellari, jadval mantig'i, tool-loop, testlar, bot va veb-chat kodini yozish; hujjatlar (DECISIONS) |

## Ma'lumotlar
- Faqat soxta test ma'lumotlar (`seed_demo`). Bepul Gemini tarifida ma'lumot mahsulotni yaxshilashga ishlatilishi mumkin — haqiqiy bemor ma'lumoti yuborilmaydi.
