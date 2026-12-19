# Kotib rejimi (ovoz o'zimizda matnga aylanadi)

`SCRIBE_STT=kotib` bo'lsa: ovoz -> Kotib STT (shu kompyuter) -> pasport/telefon yashiriladi -> faqat matn Gemini'ga
boradi va maydonlarni to'ldiradi. `SCRIBE_STT=gemini` (sukut) — avvalgidek, ovoz Gemini'ga boradi.

1. Xizmatni ishga tushirish (alohida Python muhitida, `pip install -r stt/requirements.txt`):

       set KOTIB_MODEL=D:\qabul_model\kotib
       D:\qabul_model\v2\Scripts\python.exe stt\kotib_server.py

2. `.env` ga: `SCRIBE_STT=kotib`, so'ng Django'ni qayta ishga tushirish.

Kotib o'chiq bo'lsa yozuv tuzilmaydi va xato chiqadi: ovoz yashirincha Gemini'ga **yuborilmaydi**.
Matnda bemor ismi qolishi mumkin — u Gemini'ga boradi.
