@echo off
rem Gemini muzlatilgan: ovoz ham, matn ham shu kompyuterda (Kotib + Ollama). Internetga yuborilmaydi. Yopish uchun ikkala oynani yoping.
cd /d "%~dp0.."
if not defined KOTIB_MODEL set KOTIB_MODEL=D:\qabul_model\kotib
if not defined KOTIB_PYTHON set KOTIB_PYTHON=D:\qabul_model\v2\Scripts\python.exe
set GEMINI_FROZEN=1
start "Kotib STT" "%KOTIB_PYTHON%" stt\kotib_server.py
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001
