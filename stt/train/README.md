# Kotib'ni tibbiy nutqqa o'qitish (2026-12-20)

Asos: `Kotib/uzbek_stt_v1` (Apache 2.0). Faqat dekoder, LoRA r=16, 4 davr, RTX 3050 6 GB da ~13 daqiqa, ~2 GB videoxotira.
Ma'lumot: `data2.json` — 1116 ta sun'iy gap (bemor ma'lumoti yo'q), ovozi edge-tts bilan o'qilgan.

| Sinov (model ko'rmagan gaplar) | Asl | 1-o'qitish | 2-o'qitish |
|---|---|---|---|
| O'lchovlar, toza / shovqin | 170 / 156 (172 dan) | 171 / 162 | **172 / 170** |
| Notanish dori nomi, toza / shovqin | 31 / 13 (68 dan) | 46 / 35 | 47 / 33 |
| Tanish dori nomi, toza / shovqin | 26 / 15 (60 dan) | 48 / 40 | 49 / 43 |
| 10 ta suhbat, so'z xatosi, toza / shovqin | 7.7 / 15.4 % | 5.5 / 9.2 % | **3.3 / 6.2 %** |

Yuqoridagi jadval **sun'iy ovozda** (o'qitish va sinovda o'sha ikki ovoz). Haqiqiy ovozda manzara boshqacha:

## Haqiqiy ovoz: 28 ta o'zbekcha tibbiy YouTube videosi, 78 daqiqa, 8763 so'z

| Model | So'z xatosi | Harf xatosi | Asldan farq, 95% oraliq | Notanish dori, sun'iy toza / shovqin | O'lchovlar, toza / shovqin |
|---|---|---|---|---|---|
| Asl Kotib | **11.7 %** | 3.90 % | — | 31 / 13 (68 dan) | 170 / 156 (172 dan) |
| 2-o'qitish | 13.2 % | 4.00 % | +1.0..+2.0 (yomon) | 47 / 33 | 172 / 170 |
| 3-o'qitish (matn tuzatilgan) | 12.4 % | 3.98 % | +0.1..+1.3 (yomon) | 47 / 31 | 169 / 169 |
| **3-o'qitish, yarim kuchda (`kotib_tibbiy3`)** | 12.0 % | 3.88 % | -0.1..+0.5 (farq isbotlanmadi) | 45 / 25 | 171 / 168 |

- 2-o'qitish haqiqiy ovozda asldan yomon — ishlatilmaydi. Sababning bir qismi: o'quv matnida "insulin ni" deb ajratib
  yozilgan edi; `train.py` endi buni birlashtiradi.
- Yarim kuch = LoRA vaznlari 0.5 ga ko'paytirilgan (`aralash.py`; `LORA=lora_dec3 PRE=d3_ python aralash.py 0.5`).
- `kotib_tibbiy3` + E4B to'liq zanjiri, 10 ta sun'iy suhbat: doza 14/14, muddat 8/8, tashxis 10/10, o'lchov 12/12.
- Cheklovlar: subtitrlar to'g'ri matn deb olingan, ularda ham xato bor. Variant shu to'plamning o'zida tanlangan. Videolarda dori
  nomi va doza kam, ko'pi bitta odam nutqi; shifokor xonasidagi suhbat hali sinalmagan.
- `haqiqiy/videolar.json` — video raqamlari va kesilgan soniyalar. Ovoz va subtitrlar mualliflarniki: gitga qo'yilmaydi va
  o'qitishga ishlatilmagan, faqat sinov uchun.

Butun modelni (enkoder bilan) o'qitish so'zlarni takrorlab yubordi — ishlatilmaydi.

`kotib_tibbiy3_lora/` — oxirgi o'qitilgan qism (to'liq kuchda; 0.5 ga ko'paytirib qo'shiladi), `kotib_tibbiy2_lora/` — oldingisi. Asl model bilan birlashtirish:

    q = PeftModel.from_pretrained(WhisperForConditionalGeneration.from_pretrained(KOTIB), "kotib_tibbiy3_lora")
    for n, x in q.named_parameters():
        if "lora_B" in n: x.data *= 0.5
    q.merge_and_unload()

Tayyor birlashgan model: `D:\qabul_model\kotib_tibbiy3`. Sinash: `KOTIB_MODEL=D:\qabul_model\kotib_tibbiy3`.
Skriptlardagi yo'llar `D:\qabul_model` uchun yozilgan. Tartib: `gen.py` -> `gen2.py` -> `train.py train dec <nom>` -> `zanjir.sh`.
