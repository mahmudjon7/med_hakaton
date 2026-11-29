# Qabul AI — bitta image: sayt (gunicorn) va Telegram bot shu image'dan ishga tushadi.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_DB_PATH=/data/db.sqlite3

WORKDIR /app

# Avval faqat kutubxonalar — kod o'zgarganda bu qatlam qayta qurilmaydi
COPY requirements.txt .
RUN pip install -r requirements.txt tzdata

COPY . .

# Statik fayllar image ichida tayyor (whitenoise beradi). Bu yerdagi kalit faqat qurish uchun, ishlatilmaydi.
RUN DJANGO_SECRET_KEY=build-only DJANGO_DEBUG=0 python manage.py collectstatic --noinput \
    && useradd --system --uid 10001 --home /app qabul \
    && mkdir -p /data /data/backups && chown -R qabul:qabul /data \
    && chmod +x deploy/docker/entrypoint.sh

USER qabul
VOLUME ["/data"]
EXPOSE 8000

ENTRYPOINT ["deploy/docker/entrypoint.sh"]
CMD ["web"]
