from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from environs import Env

from .common import Common

if TYPE_CHECKING:
    from sentry_sdk.types import Event

env = Env()
env.read_env("service_config.env", recurse=False)


def _without_addresses(event: Event, _hint: dict[str, Any]) -> Event:
    """An address can hold a key: a link to a file, or to a page for a guest."""
    event.pop("request", None)
    event.pop("breadcrumbs", None)
    return event


class Production(Common):
    INSTALLED_APPS = Common.INSTALLED_APPS
    INSTALLED_APPS += ("gunicorn",)

    APP_ENV = env.str("DJANGO_APP_ENV", "production")

    # Extract hostname from PUBLIC_API_URL for ALLOWED_HOSTS / CSRF
    _public_api_url = env.str("PUBLIC_API_URL", "")
    APP_URL = urlparse(_public_api_url).hostname or "localhost"

    # Browser-visible URLs returned by /config.json to the SvelteKit SPA
    PUBLIC_API_URL = _public_api_url
    PUBLIC_CRDT_URL = env.str("PUBLIC_CRDT_URL", "")

    # Static shared secret for CRDT server → Django persistence API calls.
    # Must match CRDT_SERVER_TOKEN in deploy/service_config.env.
    # Not a JWT — never expires. Generate with: python -c "import secrets; print(secrets.token_hex(32))"
    CRDT_SERVER_TOKEN = env.str("CRDT_SERVER_TOKEN", "")

    SENTRY_KEY = env.str("SENTRY_KEY", None)
    SENTRY_ENV = env.str("SENTRY_ENV", "production")

    if APP_ENV == "production":
        DEBUG = False
        # The health check of the container, and the CRDT server, use these names
        ALLOWED_HOSTS = [APP_URL, "localhost", "api"]

        # Restrict CORS to the configured public origin only
        CORS_ORIGIN_ALLOW_ALL = False
        CORS_ALLOWED_ORIGINS = [_public_api_url] if _public_api_url else []

        # Trust X-Forwarded-Proto from reverse proxy (NPM / Caddy / nginx)
        APP_HTTPS = env.bool("DJANGO_APP_HTTPS", True)
        if APP_HTTPS:
            SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
            CSRF_TRUSTED_ORIGINS = [_public_api_url]

            # ── HTTPS security hardening ───────────────────────────────
            SECURE_HSTS_SECONDS = 31536000  # 1 year
            SECURE_HSTS_INCLUDE_SUBDOMAINS = True
            SECURE_HSTS_PRELOAD = True
            SESSION_COOKIE_SECURE = True
            CSRF_COOKIE_SECURE = True
            CSRF_COOKIE_HTTPONLY = True
            SECURE_CONTENT_TYPE_NOSNIFF = True
        else:
            SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "http")
            CSRF_TRUSTED_ORIGINS = [_public_api_url]

        if SENTRY_KEY:
            import sentry_sdk

            sentry_sdk.init(
                dsn="https://" + SENTRY_KEY + ".ingest.de.sentry.io/4507826585862224",
                environment=SENTRY_ENV,
                # Errors only. A trace is one event for each request, and a phone
                # asks for each few seconds of a recording.
                traces_sample_rate=0,
                before_send=_without_addresses,
                data_collection={
                    # A signed link or a password can be in a variable
                    "stack_frame_variables": False,
                    # The name, email and IP address of the person who is logged in
                    "user_info": False,
                    # What a job works on: for WhatsApp, a number and the message
                    "queues": False,
                },
            )
