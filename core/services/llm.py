"""Gemini klienti — LLM bilan ishlaydigan yagona joy."""
import logging
import os
import time

from django.conf import settings
from google import genai
from google.genai import errors, types

from core.services.tools import TOOL_DECLARATIONS

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}
BACKOFF_SECONDS = 2.0
GEMINI_TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_MS", "30000"))


class LLMError(RuntimeError):
    pass


class _QuotaError(Exception):
    pass


class GeminiLLM:
    def __init__(self, api_key=None, model=None, client=None, sleep=time.sleep, fallback_models=None):
        self.model = model or settings.GEMINI_MODEL
        if not self.model:
            raise LLMError("GEMINI_MODEL .env da berilmagan")
        # 429 (kvota) bo'lsa navbatdagi modelga darhol o'tiladi: bepul tarifda kvota har model uchun alohida
        if fallback_models is None:
            fallback_models = [m.strip() for m in settings.GEMINI_FALLBACK_MODELS.split(",") if m.strip()]
        self.fallback_models = [m for m in fallback_models if m != self.model]
        if client is None:
            key = api_key or settings.GEMINI_API_KEY
            if not key:
                raise LLMError("GEMINI_API_KEY .env da berilmagan")
            # Timeout majburiy: aks holda osilib qolgan so'rov bemor chatini cheksiz "yozmoqda…" holatida qoldiradi
            client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS))
        self.client = client
        self.sleep = sleep
        self.tools = [types.Tool(function_declarations=[types.FunctionDeclaration(**d) for d in TOOL_DECLARATIONS])]

    def generate(self, contents, system_instruction):
        """Bitta model chaqiruvi.

        429: zaxira model bo'lsa darhol unga o'tadi, bo'lmasa 1 marta backoff bilan qayta urinadi.
        5xx/tarmoq: 1 marta backoff bilan qayta urinadi.
        """
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=self.tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.3,
        )
        models = [self.model] + self.fallback_models
        for model in models[:-1]:
            try:
                return self._generate_one(model, contents, config, retry_429=False)
            except _QuotaError:
                log.warning("Gemini 429 (%s kvotasi tugadi), keyingi modelga o'tilmoqda", model)
        return self._generate_one(models[-1], contents, config, retry_429=True)

    def _generate_one(self, model, contents, config, retry_429):
        for attempt in range(2):
            try:
                return self.client.models.generate_content(model=model, contents=contents, config=config)
            except errors.APIError as e:
                if e.code == 429 and not retry_429:
                    raise _QuotaError() from e
                if e.code in RETRY_STATUS and attempt == 0:
                    log.warning("Gemini %s, qayta urinish", e.code)
                    self.sleep(BACKOFF_SECONDS)
                    continue
                raise LLMError(f"Gemini xatosi: {e.code}") from e
            except Exception as e:  # tarmoq xatolari
                if attempt == 0:
                    log.warning("Gemini tarmoq xatosi: %s, qayta urinish", type(e).__name__)
                    self.sleep(BACKOFF_SECONDS)
                    continue
                raise LLMError(f"Gemini tarmoq xatosi: {type(e).__name__}") from e
        raise LLMError("unreachable")

    def transcribe(self, audio_bytes, mime_type="audio/ogg"):
        """Ovozli xabarni matnga o'giradi (stretch, M6)."""
        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    "Bu audioni so'zma-so'z matnga o'gir (o'zbek yoki rus tilida bo'lishi mumkin). "
                    "Faqat matnning o'zini qaytar, izohsiz.",
                ],
            )
        except Exception as e:
            raise LLMError(f"Transkripsiya xatosi: {type(e).__name__}") from e
        text = (resp.text or "").strip()
        if not text:
            raise LLMError("Bo'sh transkripsiya")
        return text
