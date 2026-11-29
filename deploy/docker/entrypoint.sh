#!/bin/sh
# Konteyner rejimi: web (standart) | bot | boshqa buyruq (masalan: python manage.py createsuperuser)
set -e

case "$1" in
  web)
    # Har ishga tushishda migratsiya: yangi versiya chiqqanda baza o'zi yangilanadi (ma'lumot o'chmaydi)
    python manage.py migrate --noinput
    # AI-kotib uzun audio uchun 120 s kutadi — gunicorn timeout undan katta bo'lishi shart
    exec gunicorn config.wsgi:application \
      --bind 0.0.0.0:8000 \
      --workers "${WEB_WORKERS:-3}" \
      --timeout 150 \
      --access-logfile - \
      --forwarded-allow-ips "*" \
      --no-control-socket
    ;;
  bot)
    exec python -m bot.main
    ;;
  *)
    exec "$@"
    ;;
esac
