"""Kotib STT xizmati: o'zbekcha ovozni shu kompyuterda/serverda matnga o'giradi (Kotib/uzbek_stt_v1, Apache 2.0).

Django'dan alohida jarayon (torch og'ir, asosiy dasturga kirmaydi). Faqat 127.0.0.1 da tinglaydi.
Ovoz va matn saqlanmaydi, logga yozilmaydi. Ishga tushirish: stt/README.md

    POST /transcribe   (tanasi — audio fayl, Content-Type: application/octet-stream) -> {"text", "audio_seconds", "seconds"}
    GET  /health       -> {"ok": true, "device": "cuda"}
"""
import io
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import av
import numpy as np
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

RATE = 16000
MODEL = os.getenv("KOTIB_MODEL", "Kotib/uzbek_stt_v1")  # papka yoki Hugging Face nomi
PORT = int(os.getenv("KOTIB_PORT", "8030"))
MAX_BYTES = 16 * 1024 * 1024
MAX_PART = 28          # Whisper bir martada 30 soniyagacha oladi
BATCH = int(os.getenv("KOTIB_BATCH", "2"))
SILENCE = 0.002        # shundan past bo'lak — jimlik: Whisper jimlikda matn "to'qib" chiqaradi


def decode(data):
    """Har qanday audio (wav, mp3, ogg, m4a, aac, flac, webm) -> 16 kHz mono float32."""
    out = []
    with av.open(io.BytesIO(data)) as box:
        res = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        for frame in box.decode(audio=0):
            out += [f.to_ndarray().reshape(-1) for f in res.resample(frame)]
        out += [f.to_ndarray().reshape(-1) for f in res.resample(None)]
    return (np.concatenate(out) if out else np.zeros(0, np.int16)).astype(np.float32) / 32768


def split(a):
    """Uzun yozuvni o'rtaga yaqin eng jim joydan bo'ladi — so'z kesilmaydi."""
    if len(a) <= MAX_PART * RATE:
        return [a]
    mid, win = len(a) // 2, RATE // 5
    cut = min(range(mid - 4 * RATE, mid + 4 * RATE, win), key=lambda i: float(np.abs(a[i:i + win]).mean())) + win // 2
    return split(a[:cut]) + split(a[cut:])


class Kotib:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.pr = WhisperProcessor.from_pretrained(MODEL)
        self.m = WhisperForConditionalGeneration.from_pretrained(MODEL, dtype=self.dtype).to(self.device).eval()
        self.lock = threading.Lock()  # bitta videokarta — so'rovlar navbat bilan

    def transcribe(self, a):
        parts = [p for p in split(a) if len(p) > RATE // 5 and float(np.sqrt((p ** 2).mean())) > SILENCE]
        out = []
        with self.lock, torch.inference_mode():
            for i in range(0, len(parts), BATCH):
                x = self.pr(parts[i:i + BATCH], sampling_rate=RATE, return_tensors="pt", return_attention_mask=True)
                ids = self.m.generate(x.input_features.to(self.device, self.dtype),
                                      attention_mask=x.attention_mask.to(self.device),
                                      language="uz", task="transcribe", num_beams=1)
                out += [t.strip() for t in self.pr.batch_decode(ids, skip_special_tokens=True)]
        return "\n".join(t for t in out if t)


class Handler(BaseHTTPRequestHandler):
    kotib = None

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(*((200, {"ok": True, "device": self.kotib.device}) if self.path == "/health" else (404, {"error": "yo'q"})))

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        # octet-stream sharti: begona veb-sahifa brauzer orqali bu manzilga yashirincha so'rov yubora olmaydi
        if self.path != "/transcribe" or self.headers.get("Content-Type") != "application/octet-stream":
            return self._send(404, {"error": "yo'q"})
        if not 0 < size <= MAX_BYTES:
            return self._send(413, {"error": "audio hajmi noto'g'ri"})
        t = time.perf_counter()
        try:
            a = decode(self.rfile.read(size))
        except (av.FFmpegError, ValueError, IndexError):
            return self._send(400, {"error": "audio ochilmadi"})
        try:
            text = self.kotib.transcribe(a)
        except RuntimeError as e:  # masalan, videokarta xotirasi yetmadi
            print("xato:", type(e).__name__, file=sys.stderr, flush=True)
            return self._send(500, {"error": "model ishlamadi"})
        sec = round(time.perf_counter() - t, 1)
        print(f"{len(a) / RATE:.0f} s ovoz -> {sec} s", flush=True)
        self._send(200, {"text": text, "audio_seconds": round(len(a) / RATE), "seconds": sec})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    Handler.kotib = Kotib()
    print(f"Kotib tayyor: http://127.0.0.1:{PORT} ({Handler.kotib.device})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
