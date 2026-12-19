# Kotib'ni tibbiy nutqqa o'qitish (2026-12-20)

Asos: `Kotib/uzbek_stt_v1` (Apache 2.0). Faqat dekoder, LoRA r=16, 4 davr, RTX 3050 6 GB da ~13 daqiqa, ~2 GB videoxotira.
Ma'lumot: `data2.json` — 1116 ta sun'iy gap (bemor ma'lumoti yo'q), ovozi edge-tts bilan o'qilgan.

| Sinov (model ko'rmagan gaplar) | Asl | 1-o'qitish | 2-o'qitish |
|---|---|---|---|
| O'lchovlar, toza / shovqin | 170 / 156 (172 dan) | 171 / 162 | **172 / 170** |
| Notanish dori nomi, toza / shovqin | 31 / 13 (68 dan) | 46 / 35 | 47 / 33 |
| Tanish dori nomi, toza / shovqin | 26 / 15 (60 dan) | 48 / 40 | 49 / 43 |
| 10 ta suhbat, so'z xatosi, toza / shovqin | 7.7 / 15.4 % | 5.5 / 9.2 % | **3.3 / 6.2 %** |

**Cheklov: hammasi sun'iy ovoz.** O'qitish va sinovda o'sha ikki sintetik ovoz ishlatilgan, shuning uchun haqiqiy odam
ovozida natija pastroq bo'lishi mumkin. Haqiqiy yozuvlarda sinalmaguncha dasturda asl Kotib qoladi.
Butun modelni (enkoder bilan) o'qitish so'zlarni takrorlab yubordi — ishlatilmaydi.

`kotib_tibbiy2_lora/` — o'qitilgan qism. Asl model bilan birlashtirish:

    PeftModel.from_pretrained(WhisperForConditionalGeneration.from_pretrained(KOTIB), "kotib_tibbiy2_lora").merge_and_unload()

Tayyor birlashgan model: `D:\qabul_model\kotib_tibbiy2`. Sinash: `KOTIB_MODEL=D:\qabul_model\kotib_tibbiy2`.
Skriptlardagi yo'llar `D:\qabul_model` uchun yozilgan. Tartib: `gen.py` -> `gen2.py` -> `train.py train dec <nom>` -> `zanjir.sh`.
