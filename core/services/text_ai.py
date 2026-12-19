"""Matn yozuvchi AI (kunlik hisobot, savol-javob): hozir Gemini, keyin o'z modelimiz.

AI_PROVIDER=gemini (standart) — GEMINI_* sozlamalari bilan.
AI_PROVIDER=local — o'z serverimizdagi model, OpenAI bilan mos API (llama.cpp server, vLLM, Ollama /v1):
    LOCAL_AI_URL=http://127.0.0.1:8080/v1   LOCAL_AI_MODEL=qwen2.5-7b-instruct   LOCAL_AI_KEY= (ixtiyoriy)
Boshqa kod faqat write() ni chaqiradi — provayder almashsa hech narsa o'zgarmaydi.
"""
import json
import os
import urllib.error
import urllib.request

from core.services.llm import LLMError
from core.services.local_llm import frozen

LOCAL_TIMEOUT = int(os.getenv("LOCAL_AI_TIMEOUT", "60"))


def provider():
    return (os.getenv("AI_PROVIDER") or "gemini").strip().lower()


def provider_label():
    return "o'z modelimiz" if provider() == "local" or frozen() else "Gemini"


class LocalLLM:
    """OpenAI bilan mos /chat/completions (bizning serverdagi model)."""

    def __init__(self, url=None, model=None, key=None, opener=urllib.request.urlopen):
        self.url = (url or os.getenv("LOCAL_AI_URL", "")).rstrip("/")
        self.model = model or os.getenv("LOCAL_AI_MODEL", "")
        self.key = key if key is not None else os.getenv("LOCAL_AI_KEY", "")
        self.opener = opener
        if not self.url or not self.model:
            raise LLMError("LOCAL_AI_URL va LOCAL_AI_MODEL .env da berilmagan")

    def write(self, system, prompt, temperature=0.4):
        body = json.dumps({"model": self.model, "temperature": temperature,
                           "messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(self.url + "/chat/completions", data=body, method="POST",
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": f"Bearer {self.key}"} if self.key else {})})
        try:
            with self.opener(req, timeout=LOCAL_TIMEOUT) as r:
                data = json.loads(r.read().decode("utf-8"))
            text = (data["choices"][0]["message"]["content"] or "").strip()
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError) as e:
            raise LLMError(f"O'z modelimiz javob bermadi: {type(e).__name__}") from e
        if not text:
            raise LLMError("AI bo'sh javob qaytardi")
        return text


_local = None


def get_writer():
    """Hozirgi provayder bo'yicha write(system, prompt) ga ega obyekt."""
    global _local
    if provider() == "local" and not frozen():  # muzlatilganda faqat LOCAL_LLM_URL, boshqa manzil emas
        if _local is None:
            _local = LocalLLM()
        return _local
    from core.views import get_service
    return get_service().llm
