"""Chrome Web Store uchun zip: manifest.json zip ildizida, server manzili ishchi domenga qo'yiladi.

    python desktop/store/build_store.py --server https://qabul.byteforce-team.uz
    -> desktop/build/qabul-ai-chrome-store.zip

Do'konga faqat HTTPS domen bilan yuklang (IP yoki sslip.io emas): kengaytma shu manzilga ulanadi.
"""
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXT = HERE.parent / "extension"
OUT = HERE.parent / "build" / "qabul-ai-chrome-store.zip"


def build(server, out=OUT):
    server = server.rstrip("/")
    if not re.match(r"^https://[a-z0-9.-]+(:\d+)?$", server):
        raise SystemExit("Server manzili https://domen ko'rinishida bo'lsin (yo'lsiz).")
    manifest = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["description"]) <= 132, "description 132 belgidan oshmasin"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(EXT.rglob("*")):
            if not f.is_file():
                continue
            data = f.read_bytes()
            if f.name == "panel.js":
                data, n = re.subn(rb'const DEFAULT_SERVER = "[^"]*";', f'const DEFAULT_SERVER = "{server}";'.encode(), data)
                assert n == 1, "panel.js da DEFAULT_SERVER topilmadi"
            z.writestr(f.relative_to(EXT).as_posix(), data)
    return out, manifest["version"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    import os
    ap.add_argument("--server", default=os.getenv("BACKEND_URL", ""),
                    help="markaziy backend (standart: .env dagi BACKEND_URL)")
    args = ap.parse_args()
    if not args.server:
        raise SystemExit("--server yoki BACKEND_URL kerak (markaziy backend manzili).")
    path, version = build(args.server)
    print(f"Tayyor: {path} (versiya {version})", file=sys.stdout)
