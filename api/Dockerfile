# A fixed Alpine: later ones have no tools for Postgres 16, the server that we run
FROM python:3.12-alpine3.23 AS base
ENV PYTHONUNBUFFERED 1

# ffmpeg converts the recordings; pg_dump and pg_restore make the backup, and must not
# be older than the server in docker-compose.yml
RUN apk add --update --no-cache gcc musl-dev libffi-dev libc-dev bash curl git \
    ffmpeg postgresql16-client

WORKDIR /app
COPY requirements/ requirements/
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements/requirements-prod.txt \
    && pip install --no-cache-dir django-configurations@git+https://github.com/jazzband/django-configurations@2.5.1 \
    && apk del git

COPY . .

RUN addgroup -S appgroup && adduser -S appuser -G appgroup \
    && mkdir /backups && chown -R appuser:appgroup /app /backups
USER appuser

# ── API target (default) ───────────────────────────────────────────────
FROM base AS api
EXPOSE 8000

# ── Background worker target ──────────────────────────────────────────
FROM base AS bgapps
CMD ["bash", "startup-bgapps.sh"]
