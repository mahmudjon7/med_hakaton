# Kotib (kerak bo'lsa ishga tushadi) -> tayyor bo'lguncha kutish -> 12 ovoz Kotib + $1 orqali
cd /c/www/hakaton
H=http://127.0.0.1:8030/health
if ! curl -sf -m 2 $H >/dev/null; then
  KOTIB_MODEL="${2:-D:/qabul_model/kotib}" nohup /d/qabul_model/v2/Scripts/python.exe stt/kotib_server.py >/d/qabul_model/kotib_out.log 2>/d/qabul_model/kotib_err.log </dev/null &
  K=$!
  until curl -sf -m 2 $H >/dev/null; do kill -0 $K 2>/dev/null || { echo "KOTIB YIQILDI"; tail -5 /d/qabul_model/kotib_err.log; exit 1; }; sleep 1; done
fi
mem(){ nvidia-smi --query-gpu=memory.used --format=csv,noheader; powershell -NoProfile -Command "\$o=Get-CimInstance Win32_OperatingSystem; 'RAM free {0:N1} GB, commit free {1:N1} GB' -f (\$o.FreePhysicalMemory/1MB),(\$o.FreeVirtualMemory/1MB)" </dev/null; }
echo "-- faqat Kotib"; mem
LOCAL_LLM_MODEL=$1 GEMINI_FROZEN=1 timeout 500 .venv/Scripts/python.exe -u -X utf8 /d/qabul_model/e2e.py 2>&1 | tail -20
echo "-- Kotib + $1"; mem; ollama ps; tail -13 /d/qabul_model/kotib_out.log; tail -3 /d/qabul_model/kotib_err.log
