#!/usr/bin/env bash
set -euo pipefail

# ── Wait for PostgreSQL ───────────────────────────────────────────────────────
echo '{"level":"info","msg":"waiting for postgres"}'
# A wrong setting also lands here, so the last line of the reason must be seen
until reason=$(python manage-prod.py check --database default 2>&1); do
  tail -n 1 <<< "$reason"
  sleep 2
done
echo '{"level":"info","msg":"postgres ready"}'

# ── Migrations & static files ─────────────────────────────────────────────────
python manage-prod.py migrate --noinput
python manage-prod.py collectstatic --noinput

# ── Start Gunicorn ────────────────────────────────────────────────────────────
echo '{"level":"info","msg":"starting gunicorn","port":"'"$PORT"'"}'
exec gunicorn \
  --bind "0.0.0.0:${PORT}" \
  --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-172.16.0.0/12,192.168.0.0/16,10.0.0.0/8}" \
  --workers=4 \
  --worker-class=gthread \
  --threads=8 \
  --timeout=120 \
  --preload \
  --logger-class=papadapi.access_log.AccessLog \
  --access-logfile=- \
  --access-logformat='%(t)s "%(r)s" %(s)s %(b)s %(M)sms "%(a)s"' \
  --error-logfile=- \
  papadapi.wsgi:application
