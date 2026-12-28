#!/usr/bin/env bash
# Run the tests on the Postgres of service_config.env: ./test-postgres.sh [paths]
# SQLite accepts comparisons that Postgres refuses. pytest makes and drops its own
# test_ databases; the real one is not touched.
set -euo pipefail
cd "$(dirname "$0")"
TEST_DATABASE_URL=$(DJANGO_SETTINGS_MODULE=papadapi.config.local DJANGO_CONFIGURATION=Local "${PY:-.venv/bin/python}" - <<'PY'
import configurations; configurations.setup()
from urllib.parse import quote
from django.conf import settings
d=settings.DATABASES["default"]
print(f"postgres://{quote(d['USER'])}:{quote(d['PASSWORD'])}@{d['HOST']}:{d['PORT']}/{d['NAME']}")
PY
)
export TEST_DATABASE_URL
exec "${PY:-.venv/bin/python}" -m pytest "${@:-papadapi}" -n "${TEST_WORKERS:-14}" --dist worksteal -q --no-cov
