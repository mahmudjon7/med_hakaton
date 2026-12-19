"""O'zimizdagi model (Ollama) — Gemini klienti o'rnida. Ma'lumot shu kompyuter/serverdan tashqariga chiqmaydi.

OllamaClient.models.generate_content() google-genai bilan bir xil ko'rinishda javob qaytaradi, shuning uchun chat,
yo'naltiruvchi, forma moslashtirish va hisobot kodi o'zgarmaydi. Internetga so'rov yuborilmaydi.

GEMINI_FROZEN=1        Gemini butunlay o'chiq (kalit bo'lsa ham klient ochilmaydi)
LOCAL_LLM_URL=http://127.0.0.1:11434   LOCAL_LLM_MODEL=gemma4:e4b
"""
import json
import os
import urllib.error
import urllib.request
from types import SimpleNamespace
from urllib.parse import urlsplit

from google.genai import types


def frozen():
    return (os.getenv("GEMINI_FROZEN") or "0").strip() == "1"


def chat_off():
    """Bemor chati kichik modelda 20 dialogdan 13 tasini bajardi (docs/EVAL_LOKAL.md) — muzlatilganda chat yopiq.
    Kuchliroq model sinash uchun LOCAL_CHAT=1."""
    return frozen() and os.getenv("LOCAL_CHAT", "").strip() != "1"


def chat_off_reply(phone=""):
    return ("Kechirasiz, yozma yordamchi hozir vaqtincha o'chirilgan. Qabulga yozilish uchun "
            + (f"registraturaga qo'ng'iroq qiling: {phone}." if phone else "klinika registraturasiga qo'ng'iroq qiling.")
            + " Ahvol og'ir bo'lsa, darhol 103 ga qo'ng'iroq qiling.")


def local_model():
    return os.getenv("LOCAL_LLM_MODEL") or "gemma4:e4b"


class LocalLLMError(RuntimeError):
    pass


def ollama_chat(messages, schema=None, temperature=0.0, num_predict=1200, num_ctx=8192, timeout=300,
                opener=urllib.request.urlopen):
    url = (os.getenv("LOCAL_LLM_URL") or "http://127.0.0.1:11434").rstrip("/")
    if urlsplit(url).hostname == "ollama.com" or local_model().endswith("cloud"):
        raise LocalLLMError("Bulutdagi model taqiqlangan: ma'lumot tashqariga chiqmasligi kerak")
    body = {"model": local_model(), "stream": False, "think": False, "messages": messages, "keep_alive": "30m",
            "options": {"temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict}}
    if schema:
        body["format"] = schema
    req = urllib.request.Request(url + "/api/chat", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with opener(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))["message"]
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        raise LocalLLMError(f"O'zimizdagi model javob bermadi: {type(e).__name__}") from e


def _messages(contents, system):
    out = [{"role": "system", "content": system}] if system else []
    for c in contents if isinstance(contents, list) else [contents]:
        if isinstance(c, str):
            out.append({"role": "user", "content": c})
            continue
        if isinstance(c, types.Part) or not hasattr(c, "parts"):
            raise LocalLLMError("Lokal modelga faqat matn yuboriladi")
        text, calls = [], []
        for p in c.parts or []:
            if p.function_call:
                calls.append({"function": {"name": p.function_call.name, "arguments": dict(p.function_call.args or {})}})
            elif p.function_response:
                out.append({"role": "tool", "tool_name": p.function_response.name,
                            "content": json.dumps(p.function_response.response, ensure_ascii=False, default=str)})
            elif p.text:
                text.append(p.text)
        if text or calls:
            msg = {"role": "assistant" if c.role == "model" else "user", "content": "\n".join(text)}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
    return out


def _tools(config):
    cfg = getattr(getattr(config, "tool_config", None), "function_calling_config", None)
    only = set(getattr(cfg, "allowed_function_names", None) or [])
    out = [{"type": "function", "function": {"name": d.name, "description": d.description or "",
                                             "parameters": d.parameters_json_schema or {"type": "object", "properties": {}}}}
           for t in (config.tools or []) for d in (t.function_declarations or []) if not only or d.name in only]
    return out, only


def _step_schema(tools, must_call):
    """Kichik model funksiyani o'zi chaqirmay «tekshiraman» deb qo'yadi. Shuning uchun har qadam qat'iy JSON:
    yoki bitta funksiya (o'z argumentlari bilan), yoki bemorga javob."""
    steps = [{"type": "object", "properties": {"action": {"type": "string", "enum": [t["function"]["name"]]},
                                               "args": t["function"]["parameters"]}, "required": ["action", "args"]}
             for t in tools]
    if not must_call:
        steps.append({"type": "object", "properties": {"action": {"type": "string", "enum": ["reply"]},
                                                       "text": {"type": "string"}}, "required": ["action", "text"]})
    return {"anyOf": steps}


def _step_prompt(tools):
    lines = [f"- {t['function']['name']}({', '.join((t['function']['parameters'].get('properties') or {}))}): "
             f"{t['function']['description']}" for t in tools]
    return ("\n\nFUNKSIYALAR:\n" + "\n".join(lines) + "\n\nHAR QADAMDA bitta JSON qaytar: funksiya kerak bo'lsa "
            '{"action": "funksiya_nomi", "args": {...}}, bemorga yozish uchun {"action": "reply", "text": "..."}. '
            "Bo'sh vaqt, sana, mutaxassislik, hujjat yoki qabul haqida funksiya natijasisiz HECH NARSA aytma: avval "
            "funksiyani chaqir. «Tekshiraman», «saqlayman» deb yozma — darhol o'sha funksiyani chaqir.")


def _as_steps(messages):
    """Tarixdagi funksiya chaqiruvlari ham shu JSON ko'rinishida — model o'z namunasini ko'radi."""
    out = []
    for m in messages:
        if m["role"] == "assistant":
            for c in m.get("tool_calls") or []:
                out.append({"role": "assistant", "content": json.dumps(
                    {"action": c["function"]["name"], "args": c["function"]["arguments"]}, ensure_ascii=False)})
            if m["content"]:
                out.append({"role": "assistant", "content": json.dumps({"action": "reply", "text": m["content"]},
                                                                       ensure_ascii=False)})
        elif m["role"] == "tool":
            out.append({"role": "user", "content": f"[{m['tool_name']} natijasi] {m['content']}"})
        else:
            out.append(m)
    return out


class OllamaClient:
    def __init__(self, chat=ollama_chat):
        self.chat = chat
        self.models = self

    def generate_content(self, model, contents, config):
        tools, only = _tools(config)
        system = str(config.system_instruction or "")
        if only:
            system += f"\n\nHozir albatta {', '.join(sorted(only))} funksiyasini chaqir."
        schema, messages = config.response_json_schema, _messages(contents, system)
        if tools:
            schema, messages = _step_schema(tools, bool(only)), _as_steps(_messages(contents, system + _step_prompt(tools)))
        msg = self.chat(messages, schema=schema, temperature=0.0 if tools else config.temperature or 0.0)
        text, calls = (msg.get("content") or "").strip(), []
        if tools:
            try:
                step = json.loads(text)
            except ValueError as e:
                raise LocalLLMError("Lokal model javobi JSON emas") from e
            if step.get("action") == "reply":
                text = str(step.get("text") or "").strip()
            else:
                text, calls = "", [types.FunctionCall(name=step["action"], args=step.get("args") or {})]
        parts = ([types.Part(text=text)] if text else []) + [types.Part(function_call=c) for c in calls]
        content = types.Content(role="model", parts=parts) if parts else None
        return SimpleNamespace(text=text, function_calls=calls, usage_metadata=None,
                               candidates=[SimpleNamespace(content=content)] if content else [])
