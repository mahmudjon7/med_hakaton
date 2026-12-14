# Qabul AI — desktop dastur va brauzer kengaytmasi

Shifokor qabulni yozadi → AI yozuv tuzadi → dastur ochiq formadagi (DMED yoki boshqa tizim) maydonlarni o'zi topadi
va birin-ketin to'ldiradi. **«Saqlash» / «Ko'rikni yakunlash»ni faqat shifokor bosadi** — dastur tugma bosmaydi va
hech qayerga hech narsa o'zi yubormaydi.

Og'ir ish serverda: ovoz → matn → tuzilgan yozuv (`/api/desktop/scribe`), "qaysi qiymat qaysi maydonga"
(`/api/desktop/map`, `core/services/field_map.py`). Kompyuterda faqat mikrofon, oynani o'qish va yozish.

## Shifokor uchun (2 daqiqa)

1. `QabulAI.exe` ni oching. Birinchi ochilishda o'zi o'rnatiladi: ish stolida «Qabul AI» yorlig'i paydo bo'ladi
   (admin huquqi kerak emas). Windows «himoya qildi» desa: «Подробнее / More info» → «Выполнить / Run anyway».
2. Paneldagi «🧩 Kengaytma» bo'limidan olingan **kirish kalitini** (QK-XXXX-XXXX) «Login» maydoniga yozing, parolni bo'sh
   qoldiring → «Kirish». (Panel login va paroli bilan ham kirish mumkin.)
3. **● Yozishni boshlash** → bemor bilan odatdagidek gaplashing → **■ Tugatish**. AI 10–60 soniyada yozuv tuzadi.
4. DMED'da kerakli oynani (yangi ko'rik) oching, Qabul AI'da shu oynani tanlang → **Maydonlarni topish**.
5. Ro'yxatni tekshiring (qiymatni ikki marta bosib o'zgartirish mumkin) → **Belgilanganlarni to'ldirish**.
6. Formani ko'zdan kechirib, «Saqlash»ni o'zingiz bosing.

## Brauzer kengaytmasi (desktopsiz ham ishlaydi)

Edge yoki Chrome yon paneli — xuddi shu ish, faqat brauzer ichida. Eng oson yo'l: panel → «🧩 Kengaytma» → zip'ni yuklab
olish (server manzili ichiga qo'yilgan) → kalit olish → kengaytmaga kalitni kiritish. Qo'lda o'rnatish:
`edge://extensions` (yoki `chrome://extensions`) → «Developer mode» → «Load unpacked» → `extension` papkasi
(desktop dastur uni `%LOCALAPPDATA%\Programs\QabulAI\kengaytma` ga o'zi chiqaradi; dasturdagi «Brauzer kengaytmasi»
havolasi ham shu qadamlarni ko'rsatadi). Mikrofonga birinchi marta alohida sahifada ruxsat so'raladi.

## Qanday ishlaydi

| Qism | Fayl |
|---|---|
| Oynani o'qish va yozish (Windows UI Automation) | `src/Scanner.cs` |
| Oyna: kirish, mikrofon (MCI, WAV 16 kHz), ro'yxat | `src/MainForm.cs`, `src/Recorder.cs` |
| Server bilan aloqa, token (DPAPI bilan shifrlangan) | `src/Api.cs` |
| O'rnatish (o'zini ko'chiradi, yorliq, kengaytma) | `src/Install.cs` |
| Kengaytma: yon panel va sahifani to'ldirish | `extension/panel.js`, `extension/content.js` |

* Oddiy maydonlar: qiymat qo'yiladi va `input/change` hodisalari chiqadi (React/Vue sahifalarida ham saqlanadi).
* Ro'yxatlar (select): mos variant tanlanadi; mos variant bo'lmasa — tegilmaydi.
* Shablonli matn muharriri ("Жалобы: …", "Анамнез: …" bo'limlari, iframe ichida ham): faqat sarlavhadan keyingi
  matn almashtiriladi, sarlavha va boshqa bo'limlar o'zgarmaydi.

## Yig'ish va sinov

    build.cmd                         (Windows'dagi .NET Framework 4 kompilyatori, hech narsa o'rnatilmaydi)
    build\QabulAI.exe scan "Sinov forma" > build\scan.json
    build\QabulAI.exe fill "Sinov forma" build\fill.json

Sinov sahifalar: `sinov_forma.html` (aralash tilli 20 maydon), `sinov_shablon.html` (React uslubidagi maydonlar +
shablonli muharrir). `build\portable.txt` bo'lsa, dastur o'rnatilmaydi (ishlab chiquvchi rejimi).
