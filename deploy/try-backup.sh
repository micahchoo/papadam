#!/usr/bin/env bash
# Proves the backup on this computer: saves the running development copy, brings it
# back in a new empty database and bucket, compares both, and removes what it made.
# The running copy is only read. Needs the services of dev.yml.
set -euo pipefail
cd "$(dirname "$0")/../api"
POSTGRES=${POSTGRES_CONTAINER:-deploy-postgres-1}
WORK=$(mktemp -d)
mkdir "$WORK/bin"
for tool in pg_dump pg_restore psql; do
  # The programs of the server's own version, from its container
  printf '#!/bin/sh\nexec docker exec -i -e PGUSER -e PGPASSWORD %s %s "$@"\n' "$POSTGRES" "$tool" > "$WORK/bin/$tool"
  chmod +x "$WORK/bin/$tool"
done
export PATH="$WORK/bin:$PATH" DJANGO_SETTINGS_MODULE=papadapi.config.local DJANGO_CONFIGURATION=Local
set -a; . ./service_config.env; set +a
run() { .venv/bin/python manage.py "$@"; }

HERE=$DB_URL
THERE="${DB_URL%/*}/papadam_try_backup"
BUCKET=$PAPAD_STORAGE_BUCKET_NAME
make_and_remove() {
  DB_URL=$HERE TRY_BUCKET=papadam-try-backup run shell -c "
import os
from django.db import connection
from django.core.files.storage import default_storage as st
client, bucket = st.connection.meta.client, os.environ['TRY_BUCKET']
assert bucket != st.bucket_name
if bucket in [b['Name'] for b in client.list_buckets()['Buckets']]:
    for page in client.get_paginator('list_objects_v2').paginate(Bucket=bucket):
        for o in page.get('Contents', []): client.delete_object(Bucket=bucket, Key=o['Key'])
    client.delete_bucket(Bucket=bucket)
connection.cursor().execute('DROP DATABASE IF EXISTS papadam_try_backup')
if '$1' == 'make':
    connection.cursor().execute('CREATE DATABASE papadam_try_backup')
    client.create_bucket(Bucket=bucket)
" > /dev/null
}
trap 'make_and_remove remove; rm -rf "$WORK"' EXIT

LOOK="
from papadapi.archive.models import MediaStore as M
from papadapi.annotate.models import Annotation as A
from papadapi.users.models import User as U
import hashlib
rows = sorted((str(m.uuid), m.name, m.upload.name) for m in M.objects.all())
content = hashlib.sha256(b''.join(m.upload.open().read() for m in M.objects.order_by('uuid') if m.upload)).hexdigest()[:16]
print('LOOK', len(rows), 'recordings', A.objects.count(), 'notes', U.objects.count(), 'people', hashlib.sha256(repr(rows).encode()).hexdigest()[:12], content)"

run backup "$WORK/backup" | tail -1
run shell -c "$LOOK" | grep LOOK > "$WORK/here"
make_and_remove make
export DB_URL=$THERE PAPAD_STORAGE_BUCKET_NAME=papadam-try-backup
# Nothing may reach the queue of the running copy
export REDIS_URL=redis://127.0.0.1:1/0
run migrate > /dev/null
run restore_backup "$WORK/backup" 2>&1 | grep -E "Restored|CommandError" || true
run shell -c "$LOOK" | grep LOOK > "$WORK/there"
export DB_URL=$HERE PAPAD_STORAGE_BUCKET_NAME=$BUCKET
cat "$WORK/here" "$WORK/there"
cmp "$WORK/here" "$WORK/there" && echo "The backup brings everything back."
