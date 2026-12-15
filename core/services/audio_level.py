"""Audio balandligini tenglash: past yozilgan mikrofon (masalan -35 dBFS) AI uchun deyarli jimlik bo'ladi.

Faqat 16-bit PCM WAV (desktop dastur va brauzer kengaytmasi shu formatda yuboradi); boshqa formatlar o'zgarmaydi.
"""
import io
import wave
from array import array

TARGET = 0.7 * 32767   # eng baland nuqta ~ -3 dBFS
MAX_GAIN = 40.0         # shovqinni cheksiz kuchaytirmaslik uchun
QUIET_GAIN = 12.0       # bundan katta kuchaytirish kerak bo'lsa — mikrofon juda past


def normalize_wav(data: bytes):
    """-> (yangi_baytlar, kuchaytirish). WAV bo'lmasa yoki allaqachon baland bo'lsa — (data, 1.0)."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            params = w.getparams()
            if params.sampwidth != 2 or params.comptype != "NONE":
                return data, 1.0
            raw = w.readframes(params.nframes)
    except (wave.Error, EOFError):
        return data, 1.0
    s = array("h", raw)
    if not s:
        return data, 1.0
    step = max(1, len(s) // 200_000)                      # tezlik uchun tanlama
    a = sorted(abs(x) for x in s[::step])
    peak = a[int(len(a) * 0.999)] or 1                    # bitta "chiq" etgan tovush hisobga olinmaydi
    gain = min(TARGET / peak, MAX_GAIN)
    if gain <= 1.2:
        return data, 1.0
    out = array("h", (max(-32767, min(32767, int(x * gain))) for x in s))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as o:
        o.setparams(params)
        o.writeframes(out.tobytes())
    return buf.getvalue(), gain


def trim_silence(data: bytes, hang=1.2, pre=0.3, frame_ms=30):
    """WAV'dan uzun jimliklarni olib tashlaydi (Gemini audio tokeni soniyaga qarab — jimlik ham pul).

    Gapdan keyin `hang` soniya va gapdan oldin `pre` soniya qoldiriladi, so'zlar kesilmaydi.
    -> (yangi_baytlar, olib tashlangan_soniya). WAV emas yoki deyarli hammasi jim bo'lsa — (data, 0).
    """
    try:
        with wave.open(io.BytesIO(data)) as w:
            params = w.getparams()
            if params.sampwidth != 2 or params.comptype != "NONE" or params.nchannels != 1:
                return data, 0
            raw = w.readframes(params.nframes)
    except (wave.Error, EOFError):
        return data, 0
    s = array("h", raw)
    rate = params.framerate
    n = max(1, int(rate * frame_ms / 1000))
    if len(s) < n * 10:
        return data, 0
    energy = []
    for i in range(0, len(s) - n + 1, n):
        seg = s[i:i + n:4]
        energy.append(sum(x * x for x in seg) / max(1, len(seg)))
    floor = sorted(energy)[len(energy) // 5]               # shovqin darajasi: eng past 20%
    thr = max(150 ** 2, floor * 6)                          # ~2.5 baravar balandroq (energiya — kvadrat)
    voice = [e > thr for e in energy]
    hang_f, pre_f = int(hang * 1000 / frame_ms), int(pre * 1000 / frame_ms)
    keep = [False] * len(voice)
    last = -10 ** 9
    for i, v in enumerate(voice):
        if v:
            last = i
            for j in range(max(0, i - pre_f), i):
                keep[j] = True
        if i - last <= hang_f:
            keep[i] = True
    kept = sum(keep)
    if kept * frame_ms < 1000:                              # gap topilmadi — o'zgartirmaymiz (AI o'zi aytadi)
        return data, 0
    removed = (len(keep) - kept) * frame_ms / 1000
    if removed < 2:
        return data, 0
    out = array("h")
    for i, k in enumerate(keep):
        if k:
            out.extend(s[i * n:(i + 1) * n])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(rate)
        o.writeframes(out.tobytes())
    return buf.getvalue(), removed
