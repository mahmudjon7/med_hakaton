"""Ovozni matnga o'girish: Gemini (sukut) yoki o'zimizdagi Kotib xizmati (stt/kotib_server.py).

SCRIBE_STT=kotib bo'lsa ovoz tashqariga chiqmaydi. Xizmat ishlamasa — xato; ovoz Gemini'ga O'TKAZILMAYDI.
"""
import json
import os
import urllib.error
import urllib.request


class STTError(RuntimeError):
    pass


def own_stt():
    """Gemini muzlatilgan bo'lsa ham ovoz faqat o'zimizda matnga aylanadi."""
    return os.getenv("GEMINI_FROZEN", "").strip() == "1" or (os.getenv("SCRIBE_STT") or "").strip().lower() == "kotib"


def transcribe(audio_bytes, opener=urllib.request.urlopen):
    url = (os.getenv("KOTIB_URL") or "http://127.0.0.1:8030").rstrip("/")
    req = urllib.request.Request(url + "/transcribe", data=audio_bytes, method="POST",
                                 headers={"Content-Type": "application/octet-stream"})
    try:
        with opener(req, timeout=int(os.getenv("KOTIB_TIMEOUT") or "600")) as r:
            return str(json.loads(r.read().decode("utf-8"))["text"] or "").strip()
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as e:
        raise STTError(f"Kotib xizmati javob bermadi: {type(e).__name__}") from e
