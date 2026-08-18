#!/bin/sh
set -eu

uv run python manage.py migrate --noinput
if [ -n "${DEMO_USER_EMAIL:-}" ] && [ -n "${DEMO_USER_PASSWORD:-}" ]; then
  uv run python manage.py create_demo_user
fi
exec "$@"
