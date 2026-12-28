#!/usr/bin/env bash
set -euo pipefail

echo '{"level":"info","msg":"waiting for postgres"}'
# A wrong setting also lands here, so the last line of the reason must be seen
until reason=$(python manage-prod.py check --database default 2>&1); do
  tail -n 1 <<< "$reason"
  sleep 2
done
echo '{"level":"info","msg":"postgres ready, starting arq worker"}'

exec python -m arq papadapi.worker.WorkerSettings
