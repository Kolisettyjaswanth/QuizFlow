#!/bin/sh
set -eu
: "${DATABASE_URL:?Provide PostgreSQL connection URL}"
: "${SECRET_KEY:?Set a random secret}"
: "${APP_HOST:=${RENDER_EXTERNAL_HOSTNAME:?Set APP_HOST to the public hostname}}"
export APP_HOST
python manage.py migrate --noinput
python manage.py setuptrainer
exec python -m uvicorn config.asgi:application --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log --lifespan on
