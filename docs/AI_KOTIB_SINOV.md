# AI-kotib — o'zbekcha ovoz bilan sinov

Maqsad: Gemini o'zbekcha qabul suhbatini qanchalik to'g'ri yozib, tuzilgan yozuvga aylantirishini tekshirish.
**Faqat soxta ma'lumot** (ism, telefon — o'ylab topilgan). Haqiqiy bemor suhbatini bepul Gemini tarifida yubormang.

## Qanday sinash

**1-usul (tavsiya) — to'g'ridan-to'g'ri panelda:**
1. `http://127.0.0.1:8000/panel/` → bugungi yoki ertangi qabul qatoridagi **AI-kotib** tugmasi.
2. Katta mikrofon tugmasini bosing → brauzer ruxsat so'raydi → **Ruxsat berish**.
3. Ikki kishi quyidagi suhbatni o'z so'zi bilan, odatdagi tezlikda o'ynaydi (o'qib berish shart emas — tabiiy gapiring, biroz rus so'zlari aralashsa ham bo'ladi).
4. Tugmani yana bosing → 10–30 soniyada yozuv maydonlari to'ladi.
5. Tekshiring: nima to'g'ri, nima xato yozildi — menga ayting yoki skrinshot yuboring.

**2-usul — telefonda yozib olish:** diktofon bilan yozing (m4a/mp3/ogg), faylni `C:\www\hakaton\` papkasiga tashlang va nomini ayting — men sinab, natijani yozib beraman.

## Ssenariy 1 — Terapevt (≈1,5 daqiqa)

> **Shifokor:** Assalomu alaykum, keling, o'tiring. Nima bezovta qilyapti?
> **Bemor:** Vaalaykum assalom. Bir haftadan beri oshqozonim og'riyapti, ayniqsa ovqatdan keyin. Ba'zan jig'ildon qaynaydi.
> **Shifokor:** Og'riq qayerda — yuqoridami? Ko'ngil aynishi, qusish bo'ldimi?
> **Bemor:** Ha, kindikdan yuqorida. Qusish bo'lmadi, ozgina ko'nglim ayniydi. Ertalab qahva ichaman, achchiq ovqatni yaxshi ko'raman.
> **Shifokor:** Oldin shunaqa bo'lganmi? Biror dori ichyapsizmi?
> **Bemor:** Ikki yil oldin gastrit deyishgan. Hozir dori ichmayapman, faqat og'riganda soda ichdim.
> **Shifokor:** Qorinni ko'raman… yuqori qismida bosganda og'riq bor. Bosim bir yuz yigirma ga sakson.
> **Shifokor:** Menimcha bu gastrit qo'zg'algan. Omeprazol yigirma milligramm, ertalab nonushtadan oldin, o'n to'rt kun. Achchiq, qovurilgan ovqat va qahvani to'xtating. Soda ichmang.
> **Shifokor:** Gastroskopiyaga yo'llanma beraman. Ikki haftadan keyin natija bilan keling. Qora rangli najas yoki qonli qusish bo'lsa, darhol tez yordamga qo'ng'iroq qiling.
> **Bemor:** Xo'p, rahmat doktor.

**Kutilgan yozuv:** shikoyat — 1 hafta ovqatdan keyin epigastral og'riq, jig'ildon qaynashi, ko'ngil aynishi; anamnez — 2 yil oldin gastrit, soda ichgan, qahva va achchiq ovqat; ko'rik — epigastriyda bosganda og'riq, QB 120/80; tashxis — gastrit qo'zg'alishi **(taxmin)**; tavsiya — omeprazol 20 mg ertalab nonushtadan oldin 14 kun, parhez, soda ichmaslik, gastroskopiya, qora najas/qonli qusishda tez yordam; keyingi qabul — 2 haftadan keyin natija bilan.

## Ssenariy 2 — Kardiolog (≈1 daqiqa, aralash til)

> **Shifokor:** Xush kelibsiz. Qanday shikoyat bilan keldingiz?
> **Bemor:** Doktor, zinapoyadan chiqqanda yuragim tez uradi, hansirayman. Oxirgi bir oyda.
> **Shifokor:** Ko'krakda og'riq bo'ladimi? Oyoqlar shishadimi?
> **Bemor:** Og'riq yo'q, лекин кечқурун оёғим шишади, ozgina.
> **Shifokor:** EKG qilamiz. Puls to'qson besh, bosim bir yuz qirq ga to'qson.
> **Shifokor:** Yurak yetishmovchiligini istisno qilishimiz kerak. Exokardiografiya va qon tahlili qiling. Hozircha tuzni kamaytiring, kuniga vazningizni o'lchang. Bir haftadan keyin natijalar bilan keling.

**Kutilgan:** tashxis maydonida qat'iy tashxis **bo'lmasligi** kerak ("istisno qilish kerak" — taxmin/tekshiruv), ruscha-kirill bo'lagi o'zbekcha yozuvga to'g'ri o'tishi kerak.

## Natijani baholash

| Nima tekshiriladi | Yaxshi | Yomon |
|---|---|---|
| Raqamlar (bosim, doza, kunlar) | aniq | xato yoki tushib qolgan |
| Tashxis | faqat shifokor aytgani, "(taxmin)" saqlangan | AI o'zidan tashxis qo'shgan |
| Dori | nom va doza to'g'ri | boshqa dori yoki doza |
| Ogohlantirish belgilari | tavsiyada bor | tushib qolgan |
| Kim gapirgani | Shifokor/Bemor to'g'ri ajratilgan | aralashgan |
