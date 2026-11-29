# Serverga joylash

Ikki usul bor. **A — Docker (tavsiya)**: bitta buyruq, HTTPS avtomatik. **B — qo'lda** (systemd + nginx) — pastda, zaxira.

Kerak: 1 vCPU, 1 GB RAM yetarli. Domen (yoki subdomen) VPS IP manziliga `A` yozuv bilan yo'naltirilgan bo'lsin.
Quyida `DOMEN` — masalan `qabul.example.uz`.

---

## A. Docker bilan (tavsiya)

Uchta konteyner: **web** (sayt, panel, API — gunicorn), **bot** (barcha klinikalarning Telegram botlari),
**caddy** (HTTPS sertifikatni o'zi oladi va yangilaydi). Baza `qabul_data` volume'da (`/data/db.sqlite3`) —
konteyner yangilansa ham saqlanadi. Har ishga tushishda migratsiya avtomatik.

### 1. Docker o'rnatish va loyiha

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo git clone <REPO_URL> /srv/qabul && cd /srv/qabul
sudo cp .env.example .env && sudo nano .env
```

`.env` da to'ldiring (qolganlari B usuldagidek):

```
DOMAIN=qabul.example.uz
DJANGO_SECRET_KEY=<python3 -c "import secrets;print(secrets.token_urlsafe(50))">
GEMINI_API_KEY=<AI Studio kaliti>
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_FALLBACK_MODELS=gemini-3.1-flash-lite
BOT_SHARED_SECRET=<tasodifiy satr>
```

`DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `BACKEND_URL` ni yozish shart emas —
`docker-compose.yml` ularni `DOMAIN` dan o'zi qo'yadi (`BASE_DOMAIN` ham).

**Klinika subdomenlari.** Har klinika o'z subdomenida: `https://<qisqa-nom>.DOMEN/` — klinika sayti (AI faqat
shu klinikaga yozadi), `https://<qisqa-nom>.DOMEN/admin` — shu klinikaning paneli (boshqa klinika xodimi u yerda
kira olmaydi). DNS da ikkita A yozuv: `@` va `*` -> server IP. Sertifikat har subdomen uchun birinchi kirishda
olinadi, faqat bazadagi klinikalar uchun (Caddy `on_demand_tls` -> `/api/tls-check`). Domen bo'lmasa:
`DOMAIN=<IP>.sslip.io` — subdomenlar (`klinika-1.<IP>.sslip.io`) DNS siz ham ishlaydi.

### 2. Ishga tushirish

```bash
sudo docker compose up -d --build
sudo docker compose ps                     # web: healthy, bot va caddy: Up
```

Bir necha soniyadan keyin `https://DOMEN/` ochiladi (sertifikat avtomatik).

### 3. Akkauntlar va demo

```bash
sudo docker compose exec web python manage.py createsuperuser          # platforma egasi (siz)
sudo docker compose exec web python manage.py prepare_demo --owner     # hakamlar uchun demo + akkauntlar
sudo docker compose exec web python manage.py seed_network_demo        # ixtiyoriy: bir nechta demo klinika
```

### 4. Mavjud bazani ko'chirish (kompyuterdagi db.sqlite3 bilan ishlamoqchi bo'lsangiz)

```bash
sudo docker compose stop web bot
sudo docker run --rm -v qabul_data:/data -v "$PWD":/src alpine \
  sh -c "cp /src/db.sqlite3 /data/db.sqlite3 && chown 10001:10001 /data/db.sqlite3"
sudo docker compose start web bot         # migratsiyalar o'zi qo'llanadi
```

### 5. Kundalik ish

```bash
sudo docker compose logs -f web           # sayt loglari
sudo docker compose logs -f bot           # bot loglari
sudo docker compose exec web python manage.py backup_db     # zaxira: /data/backups/ (oxirgi 30 tasi qoladi)
```

Kunlik avtomatik zaxira (cron, `sudo crontab -e`):

```
0 3 * * * cd /srv/qabul && docker compose exec -T web python manage.py backup_db
```

Zaxirani kompyuterga olish: `sudo docker compose cp web:/data/backups ./backups`.

### 6. Yangilash

```bash
cd /srv/qabul && sudo git pull
sudo docker compose up -d --build         # yangi image, migratsiya avtomatik, baza saqlanadi
```

### Lokal sinov (o'z kompyuteringizda, HTTPS siz)

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml up --build
```

Sayt: `http://localhost:8080`. Bu yerda baza alohida volume'da — kompyuterdagi `db.sqlite3` ga tegmaydi.
Telegram bot tokeni bir vaqtda faqat bitta joyda ishlaydi: lokal sinovda haqiqiy tokenli bot ishlayotgan bo'lsa,
`bot` konteynerini to'xtating (`docker compose stop bot`).

---

## B. Qo'lda (systemd + nginx) — zaxira usul

### 1. Server tayyorlash

```bash
sudo apt update && sudo apt install -y python3 python3-venv git nginx certbot python3-certbot-nginx
sudo adduser --system --group --home /srv/qabul qabul
sudo -u qabul git clone <REPO_URL> /srv/qabul
cd /srv/qabul
sudo -u qabul python3 -m venv .venv
sudo -u qabul .venv/bin/pip install -r requirements.txt
```

### 2. `.env` (repoda yo'q — qo'lda yaratiladi)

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

### 3. Baza, statik fayllar, demo va hakamlar akkaunti

```bash
sudo -u qabul .venv/bin/python manage.py migrate
sudo -u qabul .venv/bin/python manage.py collectstatic --noinput
sudo -u qabul .venv/bin/python manage.py createsuperuser          # platforma egasi (sizning shaxsiy akkauntingiz)
sudo -u qabul .venv/bin/python manage.py prepare_demo --owner     # Demo klinika + hakamlar test akkauntlari (parol chiqadi)
```

### 4. Xizmatlar (web + bot) va nginx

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

### 5. Tekshirish

- `https://DOMEN/` — bemorlar sayti, `https://DOMEN/k/demo/` — Demo klinika (AI bilan).
- `https://DOMEN/admin` — panelga kirish (hakam akkaunti -> klinika paneli).
- Loglar: `sudo journalctl -u qabul-web -f`, `sudo journalctl -u qabul-bot -f`.
- Bot: Super panel -> klinika -> Telegram tokeni kiriting; 1 daqiqada ulanadi (`journalctl -u qabul-bot`).

### 6. Yangilash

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
