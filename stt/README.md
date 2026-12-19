# Gemini muzlatilgan rejim (hammasi o'zimizda)

`.env` ga `GEMINI_FROZEN=1`: ovoz -> Kotib -> pasport/telefon yashiriladi -> Ollama'dagi model (`LOCAL_LLM_MODEL`,
sukut `gemma4:e4b`) + qoidalar -> maydonlar. Gemini kaliti bo'lsa ham klient ochilmaydi, xatoda ham Gemini'ga qaytmaydi.
Bir bosishda: `stt\kotib_rejim.bat`. Kerak: Kotib modeli va `ollama pull gemma4:e4b`.

- Bemor chati bu rejimda o'chiq (kichik model 20 dialogdan 13 tasini bajardi, Gemini 20 tasini): telefon va 103 ko'rsatiladi.
- Tashxis faqat suhbatda aytilgan bo'lsa yoziladi, MKB-10 qisqa jadvaldan, o'lchovlar qoidadan olinadi.
- Jadval (`core/services/local_scribe.py` ICD) va dori ro'yxatini shifokor tekshirishi kerak.

# Faqat ovoz o'zimizda (Kotib + Gemini matn)

`SCRIBE_STT=kotib` bo'lsa: ovoz -> Kotib STT (shu kompyuter) -> pasport/telefon yashiriladi -> faqat matn Gemini'ga
boradi va maydonlarni to'ldiradi. `SCRIBE_STT=gemini` (sukut) — avvalgidek, ovoz Gemini'ga boradi.

1. Xizmatni ishga tushirish (alohida Python muhitida, `pip install -r stt/requirements.txt`):

       set KOTIB_MODEL=D:\qabul_model\kotib
       D:\qabul_model\v2\Scripts\python.exe stt\kotib_server.py

2. `.env` ga: `SCRIBE_STT=kotib`, so'ng Django'ni qayta ishga tushirish.

Kotib o'chiq bo'lsa yozuv tuzilmaydi va xato chiqadi: ovoz yashirincha Gemini'ga **yuborilmaydi**.
Matnda bemor ismi qolishi mumkin — u Gemini'ga boradi.
