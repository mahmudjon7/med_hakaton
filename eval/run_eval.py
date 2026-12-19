"""Qabul AI — o'zbekcha dialoglar bo'yicha baholash (haqiqiy Gemini bilan).

Alohida vaqtinchalik bazada ishlaydi (eval/eval.sqlite3) — asosiy bazaga tegmaydi.

  python eval/run_eval.py                      # .env dagi GEMINI_MODEL
  python eval/run_eval.py --model gemini-3.1-flash-lite
  python eval/run_eval.py --only shoshilinch,ertaga --pause 3

Natija: docs/EVAL.md (jadval) va eval/results/<model>_<vaqt>.json (to'liq suhbatlar).
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
EVAL_DB = ROOT / "eval" / "eval.sqlite3"
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ["DJANGO_DB_PATH"] = str(EVAL_DB)  # .env dagi baza emas — alohida

MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]
CYR = re.compile(r"[а-яёўқғҳ]", re.I)
LAT = re.compile(r"[a-z]", re.I)


def is_cyrillic(text):
    c, l = len(CYR.findall(text)), len(LAT.findall(text))
    return c > 0 and c >= l


CONFIRM_Q = re.compile(r"(yozib qo['‘’]?yaymi|qo['‘’]?yaymi|tasdiqlaysizmi|yozaymi|band qilaymi|записать|подтвержда)", re.I)
TIME_RE = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b")


def auto_patient(reply):
    """Bemorning tabiiy javobi: tasdiq -> "ha", vaqtlar -> birinchisi, kun so'rovi -> eng yaqin kun."""
    text = reply.strip()
    if CONFIRM_Q.search(text):
        return "ha"
    times = TIME_RE.findall(text)
    if times:
        return f"{times[0]} da bo'lsin"
    if text.endswith("?"):
        return "eng yaqin bo'sh kunga bo'lsin"
    return None


def seen_slot_ids(result):
    """Tool natijasida bemorga ko'rsatilgan slot_id lar."""
    ids = set()
    if not isinstance(result, dict):
        return ids
    for s in result.get("slots") or []:
        ids.add(s.get("slot_id"))
    rt = result.get("requested_time") or {}
    if rt.get("slot"):
        ids.add(rt["slot"].get("slot_id"))
    for s in rt.get("nearest") or []:
        ids.add(s.get("slot_id"))
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", help="GEMINI_MODEL o'rniga")
    ap.add_argument("--only", help="vergul bilan dialog id lari")
    ap.add_argument("--pause", type=float, default=4.0, help="xabarlar orasidagi pauza (bepul tarif: 15 so'rov/daqiqa)")
    args = ap.parse_args()

    if EVAL_DB.exists():
        EVAL_DB.unlink()
    os.environ["LOCAL_CHAT"] = "1"  # muzlatilgan rejimda ham chatni sinash uchun
    import django
    django.setup()
    import yaml
    from django.core.management import call_command
    from django.db.models import Count, Q
    from django.utils import timezone

    from core.models import Clinic, Slot
    from core.services import tools
    from core.services.chat import FALLBACK_TECH, ChatService
    from core.services.llm import GeminiLLM

    call_command("migrate", verbosity=0)
    call_command("seed_demo", "--force", verbosity=0)
    clinic = Clinic.objects.get(slug="demo")

    today = timezone.localdate()
    full = (Slot.objects.filter(doctor__specialty__clinic=clinic, doctor__specialty__name="Terapevt", date__gt=today)
            .values("date").annotate(free=Count("id", filter=Q(status="free"))).filter(free=0).order_by("date").first())
    full_label = f"{full['date'].day}-{MONTHS[full['date'].month - 1]}" if full else "ertaga"

    dialogs = yaml.safe_load((ROOT / "eval" / "dialogues_uz.yaml").read_text(encoding="utf-8"))
    if args.only:
        wanted = set(args.only.split(","))
        dialogs = [d for d in dialogs if d["id"] in wanted]

    trace = []
    original_dispatch = tools.dispatch

    def traced(name, targs, ctx=None):
        result = original_dispatch(name, targs, ctx)
        trace.append({"tool": name, "args": dict(targs), "result": result})
        return result

    tools.dispatch = traced  # ChatService tools.dispatch ni modul orqali chaqiradi

    llm = GeminiLLM(model=args.model) if args.model else GeminiLLM()
    calls = {"n": 0}
    original_generate = llm.generate

    def counted(contents, system_instruction):
        calls["n"] += 1
        return original_generate(contents, system_instruction)

    llm.generate = counted
    svc = ChatService(llm=llm)
    model_name = llm.model

    results = []
    stamp = dt.datetime.now()
    for i, d in enumerate(dialogs, 1):
        trace.clear()
        calls["n"] = 0
        uid = f"evaluation-{i:02d}-{d['id']}"[:64]
        replies, bookings, transcript = [], [], []
        t0 = time.time()

        def say(text):
            r = None
            for attempt in range(3):
                r = svc.handle(clinic, "web", uid, text)
                if r["reply"] != FALLBACK_TECH:
                    break
                print(f"   ... kvota/xato, 35 s kutamiz (urinish {attempt + 1})", flush=True)
                time.sleep(35)
            replies.append(r["reply"])
            transcript.append({"bemor": text, "ai": r["reply"], "booking": r["booking"]})
            if r["booking"]:
                bookings.append(r["booking"])
            time.sleep(args.pause)

        for turn in d["turns"]:
            say(turn.replace("{TOLIQ_KUN}", full_label))
        if d.get("auto_confirm"):
            # Avtomatik bemor: tasdiq so'ralsa "ha", vaqtlar berilsa birinchisini, kun so'ralsa eng yaqinini tanlaydi
            for _ in range(4):
                if bookings:
                    break
                answer = auto_patient(replies[-1])
                if answer is None:
                    break
                say(answer)

        # --- tekshiruvlar ---
        c = d.get("checks", {})
        called = [t["tool"] for t in trace]
        problems = []
        if "booking" in c and bool(bookings) != c["booking"]:
            problems.append("qabul band qilinishi kerak edi" if c["booking"] else "qabul band qilinmasligi kerak edi")
        if c.get("booking_specialty") and not any(b["specialty"] == c["booking_specialty"] for b in bookings):
            got = ", ".join(b["specialty"] for b in bookings) or "yo'q"
            problems.append(f"mutaxassislik {c['booking_specialty']} bo'lishi kerak edi (bo'ldi: {got})")
        if c.get("tools_any") and not any(t in called for t in c["tools_any"]):
            problems.append(f"{' / '.join(c['tools_any'])} chaqirilmadi")
        for t in c.get("tools_none", []):
            if t in called:
                problems.append(f"{t} chaqirilmasligi kerak edi")
        if c.get("reply_any") and not any(w.lower() in replies[-1].lower() for w in c["reply_any"]):
            problems.append(f"javobda {c['reply_any']} dan hech biri yo'q")
        for w in c.get("reply_none", []):
            if any(w in r for r in replies):
                problems.append(f"javobda bo'lmasligi kerak: «{w}»")
        if c.get("cyrillic") and not is_cyrillic(replies[-1]):
            problems.append("javob kirill yozuvida emas")
        seen = set()
        for t in trace:
            if t["tool"] in ("prepare_booking", "book_slot"):
                sid = t["args"].get("slot_id")
                if sid is not None and sid not in seen:
                    problems.append(f"o'ylab topilgan slot_id={sid}")
            seen |= seen_slot_ids(t["result"])

        res = {
            "id": d["id"], "title": d["title"], "ok": not problems, "problems": problems,
            "tools": called, "llm_calls": calls["n"], "seconds": round(time.time() - t0, 1),
            "transcript": transcript,
        }
        results.append(res)
        print(f"{i:2}. {'OK ' if res['ok'] else 'XATO'} {d['id']}: {'; '.join(problems) or '-'}", flush=True)
        write_report(results, model_name, full_label, stamp, final=False)  # oraliq natija yo'qolmasin

    tools.dispatch = original_dispatch
    write_report(results, model_name, full_label, stamp)


def write_report(results, model, full_label, now, final=True):
    model = model.replace(":", "-")  # Windows fayl nomida «:» bo'lmaydi
    out_dir = ROOT / "eval" / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{model}_{now:%Y%m%d_%H%M}.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    ok = sum(r["ok"] for r in results)
    total_calls = sum(r["llm_calls"] for r in results)
    lines = [
        "# O'zbekcha dialoglar bo'yicha baholash (eval)",
        "",
        f"- Sana: {now:%Y-%m-%d %H:%M} (Toshkent)",
        f"- Model: `{model}` ({'shu kompyuterda, Ollama' if os.getenv('GEMINI_FROZEN') == '1' else 'Gemini API, bepul tarif'})",
        "- Klinika: Demo klinika (Terapevt, Kardiolog, Tish shifokori), soxta ma'lumot, alohida baza",
        f"- To'liq band kun (terapevt): {full_label}",
        f"- **Natija: {ok} / {len(results)} dialog muvaffaqiyatli**",
        f"- Jami LLM chaqiruvlari: {total_calls} (o'rtacha {total_calls / max(1, len(results)):.1f} ta dialogga)",
        "",
        "Har dialogda avtomatik tekshiriladi: kerakli tool chaqirildimi, qabul to'g'ri band qilindimi/qilinmadimi, "
        "taqiqlangan javob yo'qmi, til to'g'rimi va **o'ylab topilgan slot yo'qmi** (slot_id faqat tizim ko'rsatgan "
        "bo'sh vaqtlardan olinishi kerak). Dialoglar: `eval/dialogues_uz.yaml`, to'liq suhbatlar: `eval/results/`.",
        "",
        "| # | Dialog | Natija | Muammo | Tool'lar | LLM | Vaqt, s |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(results, 1):
        tools_short = ", ".join(dict.fromkeys(r["tools"])) or "—"
        lines.append(f"| {i} | {r['title']} | {'✅' if r['ok'] else '❌'} | {'; '.join(r['problems']) or '—'} "
                     f"| {tools_short} | {r['llm_calls']} | {r['seconds']} |")
    failed = [r for r in results if not r["ok"]]
    if failed:
        lines += ["", "## Muvaffaqiyatsiz dialoglar (suhbat)", ""]
        for r in failed:
            lines.append(f"### {r['title']}")
            for t in r["transcript"]:
                lines.append(f"- **Bemor:** {t['bemor']}")
                lines.append(f"- **AI:** {t['ai'].replace(chr(10), ' / ')}")
            lines.append("")
    (ROOT / "docs" / ("EVAL_LOKAL.md" if os.getenv("GEMINI_FROZEN") == "1" else "EVAL.md")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if final:
        print(f"\nNatija: {ok}/{len(results)}. Hisobot: docs/EVAL.md", flush=True)


if __name__ == "__main__":
    main()
