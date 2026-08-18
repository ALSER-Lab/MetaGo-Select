#!/usr/bin/env bash
set -euo pipefail

APP_ROOT="/workspace/metago/app"
PUBLIC_HOST="${PUBLIC_HOST:-185.201.68.112}"
PUBLIC_FRONTEND_PORT="${PUBLIC_FRONTEND_PORT:-42375}"
PUBLIC_BACKEND_PORT="${PUBLIC_BACKEND_PORT:-42331}"

# Keep deployment secrets outside the repository while exporting them to
# NextAuth. Public URL/backend values below deliberately override the file.
if [ -f /workspace/frontend.env ]; then
  set -a
  source /workspace/frontend.env
  set +a
fi

cd "$APP_ROOT/Backend"
env \
  DEMO_USER_EMAIL="${DEMO_USER_EMAIL:-demo@metago.local}" \
  DEMO_USER_PASSWORD="${DEMO_USER_PASSWORD:-MetaGoDemo-2026}" \
  DJANGO_SETTINGS_MODULE=config.django.production \
  DJANGO_ALLOWED_HOSTS="$PUBLIC_HOST,localhost,127.0.0.1" \
  CORS_ALLOWED_ORIGINS="http://$PUBLIC_HOST:$PUBLIC_FRONTEND_PORT" \
  METADATA_DATABASE_PATH="$APP_ROOT/Backend/data/metago_demo.duckdb" \
  "$APP_ROOT/Backend/.venv/bin/python" manage.py create_demo_user

env \
  DJANGO_SETTINGS_MODULE=config.django.production \
  DJANGO_ALLOWED_HOSTS="$PUBLIC_HOST,localhost,127.0.0.1" \
  CORS_ALLOWED_ORIGINS="http://$PUBLIC_HOST:$PUBLIC_FRONTEND_PORT" \
  METADATA_DATABASE_PATH="$APP_ROOT/Backend/data/metago_demo.duckdb" \
  "$APP_ROOT/Backend/.venv/bin/gunicorn" config.wsgi:application \
  --bind 0.0.0.0:8000 --workers 2 \
  >>/workspace/backend.log 2>&1 &

cd "$APP_ROOT/frontend"
env \
  BACKEND_URL=http://127.0.0.1:8000 \
  NEXTAUTH_URL="http://$PUBLIC_HOST:$PUBLIC_FRONTEND_PORT" \
  npm run start -- --hostname 0.0.0.0 --port 3000 \
  >>/workspace/frontend.log 2>&1 &

echo "MetaGo Select started: http://$PUBLIC_HOST:$PUBLIC_FRONTEND_PORT"
