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
