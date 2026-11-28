# Serverga joylash (Ubuntu 22.04/24.04 VPS)

Kerak: 1 vCPU, 1 GB RAM yetarli. Domen (yoki subdomen) VPS IP manziliga `A` yozuv bilan yo'naltirilgan bo'lsin.
Quyida `DOMEN` — masalan `qabul.example.uz`.

## 1. Server tayyorlash

```bash
sudo apt update && sudo apt install -y python3 python3-venv git nginx certbot python3-certbot-nginx
sudo adduser --system --group --home /srv/qabul qabul
sudo -u qabul git clone <REPO_URL> /srv/qabul
cd /srv/qabul
sudo -u qabul python3 -m venv .venv
sudo -u qabul .venv/bin/pip install -r requirements.txt
```

## 2. `.env` (repoda yo'q — qo'lda yaratiladi)

```bash
sudo -u qabul cp .env.example .env
sudo -u qabul nano .env
```

To'ldiring:

```
DJANGO_SECRET_KEY=<uzun tasodifiy satr: python3 -c "import secrets;print(secrets.token_urlsafe(50))">
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=DOMEN
DJANGO_CSRF_TRUSTED_ORIGINS=https://DOMEN
GEMINI_API_KEY=<AI Studio kaliti>
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_FALLBACK_MODELS=gemini-3.1-flash-lite
BACKEND_URL=http://127.0.0.1:8000
BOT_SHARED_SECRET=<tasodifiy satr>
```

Telegram bot tokenlari `.env` da emas — Super panelda har klinikaga alohida kiritiladi.

## 3. Baza, statik fayllar, demo va hakamlar akkaunti

```bash
sudo -u qabul .venv/bin/python manage.py migrate
sudo -u qabul .venv/bin/python manage.py collectstatic --noinput
sudo -u qabul .venv/bin/python manage.py createsuperuser          # platforma egasi (sizning shaxsiy akkauntingiz)
sudo -u qabul .venv/bin/python manage.py prepare_demo --owner     # Demo klinika + hakamlar test akkauntlari (parol chiqadi)
```

## 4. Xizmatlar (web + bot) va nginx

```bash
sudo cp deploy/qabul-web.service deploy/qabul-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now qabul-web qabul-bot

sudo cp deploy/nginx-qabul.conf /etc/nginx/sites-available/qabul
sudo sed -i 's/DOMEN/qabul.example.uz/' /etc/nginx/sites-available/qabul   # o'z domeningiz
sudo ln -s /etc/nginx/sites-available/qabul /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d qabul.example.uz --redirect                        # HTTPS + http->https
```

## 5. Tekshirish

- `https://DOMEN/` — bemorlar sayti, `https://DOMEN/k/demo/` — Demo klinika (AI bilan).
- `https://DOMEN/admin` — panelga kirish (hakam akkaunti -> klinika paneli).
- Loglar: `sudo journalctl -u qabul-web -f`, `sudo journalctl -u qabul-bot -f`.
- Bot: Super panel -> klinika -> Telegram tokeni kiriting; 1 daqiqada ulanadi (`journalctl -u qabul-bot`).

## 6. Yangilash

```bash
cd /srv/qabul && sudo -u qabul git pull
sudo -u qabul .venv/bin/pip install -r requirements.txt
sudo -u qabul .venv/bin/python manage.py migrate
sudo -u qabul .venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart qabul-web qabul-bot
```

## Muhim

- **Bitta Telegram token faqat bitta joyda ishlashi mumkin.** Serverda bot ishga tushgach, shu tokenli botni o'z kompyuteringizda to'xtating — aks holda ikkalasi ham xato beradi.
- Gemini bepul tarifi: 15 so'rov/daqiqa/model. Hakamlar bir vaqtda sinasa sekinlashishi mumkin. **Haqiqiy klinikalar uchun AI Studio'da billing yoqing** (Gemini Plus/Pro obunasi API limitini OSHIRMAYDI — API alohida to'lanadi). Pullik tarifda limit ancha yuqori va ma'lumotlar modelni o'qitishga ishlatilmaydi.
- Zaxira: `GEMINI_API_KEYS=asosiy_kalit,zaxira_kalit` — birinchisi ishlamasa (limit, kalit xatosi, server) suhbat keyingisi bilan uzilmay davom etadi. Limit loyihaga qo'yiladi: zaxira kalit boshqa loyihadan bo'lsin.
- Baza — SQLite (`/srv/qabul/db.sqlite3`). Zaxira: `sqlite3 db.sqlite3 ".backup backup.sqlite3"` (cron bilan kuniga 1 marta).
- 30-noyabr 00:00 dan keyin hakamlar ko'radigan versiyani o'zgartirmang (hakaton qoidasi).
