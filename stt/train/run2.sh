cd /d/qabul_model/tune; export PYTHONUTF8=1 DATA=data2.json PY=/d/qabul_model/v2/Scripts/python.exe
$PY gen2.py 2>&1 | tail -4; [ -s data2.json ] || exit 1
ollama stop gemma4:e4b >/dev/null 2>&1
powershell -NoProfile -Command "\$k=(Get-NetTCPConnection -State Listen -LocalPort 8030 -EA SilentlyContinue).OwningProcess|select -First 1; if(\$k){\$p=Get-CimInstance Win32_Process -Filter \"ProcessId=\$k\"; if(\$p.CommandLine -match 'kotib_server'){Stop-Process -Id \$k -Force; 'Kotib vaqtincha toxtatildi'}}" </dev/null
for a in base "eval lora_dec dec" "train dec dec2"; do $PY -u train.py $a 2>&1 | grep -E "davr|NATIJA|Error" ; done
cd /d/qabul_model; grep -q kotib_t_dec2 score.py || sed -i 's/("T asl","kotib_t_asl.json")/("T asl","kotib_t_asl.json"),("T dec2","kotib_t_dec2.json")/' score.py
/c/www/hakaton/.venv/Scripts/python.exe -X utf8 score.py | grep -E "^(gemini|T )"
