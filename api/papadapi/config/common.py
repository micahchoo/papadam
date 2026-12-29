import os
from datetime import timedelta
from os.path import join

import dj_database_url
import structlog
from configurations import Configuration
from django.core.exceptions import ImproperlyConfigured
from environs import Env

from papadapi.config.parsers import PARSERS

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

env = Env()
env.read_env("service_config.env", recurse=False)

# ── structlog — configured once at import time ────────────────────────────────

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.ExceptionRenderer(),
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)


class Common(Configuration):

    INSTALLED_APPS = [
        "django.contrib.admin",
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "django.contrib.sessions",
        "django.contrib.messages",
        "django.contrib.staticfiles",
        # Third-party
        "rest_framework",
        "rest_framework_simplejwt",
        "rest_framework_simplejwt.token_blacklist",
        "djoser",
        "storages",
        "corsheaders",
        "djrichtextfield",
        "drf_spectacular",
        # papadam apps
        "papadapi.common",
        "papadapi.users",
        "papadapi.archive",
        "papadapi.annotate",
        "papadapi.importexport",
        "papadapi.events",
        "papadapi.crdt",
        "papadapi.exhibit",
        "papadapi.media_relation",
        "papadapi.things",
    ]

    MIDDLEWARE = [
        "django.middleware.security.SecurityMiddleware",
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.common.CommonMiddleware",
        "django.middleware.csrf.CsrfViewMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
        "django.contrib.messages.middleware.MessageMiddleware",
        "django.middleware.clickjacking.XFrameOptionsMiddleware",
        "corsheaders.middleware.CorsMiddleware",
    ]

    ALLOWED_HOSTS = ["*"]
    CORS_ORIGIN_ALLOW_ALL = True
    CORS_ALLOW_CREDENTIALS = True
    ROOT_URLCONF = "papadapi.urls"
    SECRET_KEY = env.str("DJANGO_SECRET_KEY")
    WSGI_APPLICATION = "papadapi.wsgi.application"

    # Static shared secret for CRDT server → Django persistence API calls.
    # Must match CRDT_SERVER_TOKEN in deploy/service_config.env.
    # Not a JWT — never expires. Generate with: python -c "import secrets; print(secrets.token_hex(32))"
    CRDT_SERVER_TOKEN = env.str("CRDT_SERVER_TOKEN", "")

    # Email
    EMAIL_HOST = env.str("EMAIL_HOST", None)
    if not EMAIL_HOST:
        EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    else:
        EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
        EMAIL_PORT = env.int("EMAIL_PORT", 587)
        # 465 speaks TLS from the first byte; 587 and 25 switch to it
        EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", EMAIL_PORT == 465)
        EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", EMAIL_PORT == 587)
        EMAIL_TIMEOUT = 15
        # Providers refuse mail from an address they do not know
        DEFAULT_FROM_EMAIL = env.str("DEFAULT_FROM_EMAIL")
        EMAIL_HOST_USER = env.str("EMAIL_HOST_USER", "")
        EMAIL_HOST_PASSWORD = env.str("EMAIL_HOST_PASSWORD", "")

    ADMINS = (("papadam", "admin@papadam.local"),)

    # ── Database — PostgreSQL only ────────────────────────────────────────────

    _db_url = env.str("DB_URL")
    if _db_url.startswith("sqlite"):
        raise ImproperlyConfigured(
            "SQLite is not supported in papadam. "
            "Set DB_URL to a PostgreSQL connection string: "
            "postgres://user:password@host:5432/dbname"
        )
    # The check finds a connection that a restart of the database has cut. Without it,
    # the first question after the restart fails: a recording would stay unconverted.
    DATABASES = {
        "default": dj_database_url.config(
            default=_db_url, conn_max_age=600, conn_health_checks=True
        )
    }

    # ── Redis ─────────────────────────────────────────────────────────────────

    REDIS_URL = env.str("REDIS_URL", "redis://redis:6379/0")

    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }

    # ── ARQ task queue ────────────────────────────────────────────────────────

    ARQ_QUEUES = {
        "default": {
            "host": REDIS_URL,
        }
    }

    # ── General ───────────────────────────────────────────────────────────────

    APPEND_SLASH = True
    TIME_ZONE = "Asia/Kolkata"
    LANGUAGE_CODE = "en-us"
    USE_I18N = False
    USE_L10N = True
    USE_TZ = True
    LOGIN_REDIRECT_URL = "/"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

    # ── Static files ──────────────────────────────────────────────────────────

    STATIC_ROOT = os.path.normpath(join(os.path.dirname(BASE_DIR), "staticassets"))
    STATICFILES_DIRS = [os.path.normpath(join(os.path.dirname(BASE_DIR), "static"))]
    STATIC_URL = "/static/"
    STATICFILES_FINDERS = (
        "django.contrib.staticfiles.finders.FileSystemFinder",
        "django.contrib.staticfiles.finders.AppDirectoriesFinder",
    )

    TEMPLATES = [
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "DIRS": [os.path.normpath(join(os.path.dirname(BASE_DIR), "templates"))],
            "APP_DIRS": True,
            "OPTIONS": {
                "context_processors": [
                    "django.template.context_processors.debug",
                    "django.template.context_processors.request",
                    "django.contrib.auth.context_processors.auth",
                    "django.contrib.messages.context_processors.messages",
                ],
            },
        },
    ]

    AUTH_PASSWORD_VALIDATORS = [
        {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
        {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
        {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
        {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    ]

    # ── Logging — structlog handles formatting, Django routes to stdout ───────

    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"safe_addresses": {"()": "papadapi.access_log.SafeAddresses"}},
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "filters": ["safe_addresses"],
            },
        },
        "root": {"handlers": ["console"], "level": "INFO"},
        "loggers": {
            "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
            "django.db.backends": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        },
    }

    # ── Auth ──────────────────────────────────────────────────────────────────

    AUTH_USER_MODEL = "users.User"

    SIMPLE_JWT = {
        "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
        "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
        # users/renewal.py rotates them itself, so that a lost answer logs nobody out
        "ROTATE_REFRESH_TOKENS": False,
        "BLACKLIST_AFTER_ROTATION": True,
        "UPDATE_LAST_LOGIN": True,
        "ALGORITHM": "HS256",
        "AUTH_HEADER_TYPES": ("Bearer",),
        "USER_ID_FIELD": "id",
        "USER_ID_CLAIM": "user_id",
        # A new password ends every session that began with the old one
        "CHECK_REVOKE_TOKEN": True,
    }

    # Address of the web app, for links in emails. It is the API address when
    # one proxy serves both, as in deploy/Caddyfile.
    SITE_NAME = env.str("SITE_NAME", "papadam")
    # Also call another archive in the own network. Only for a trusted building:
    # a keeper could then ask other machines there.
    SYNC_INSIDE = env.bool("SYNC_INSIDE", False)
    PUBLIC_APP_URL = env.str(
        "PUBLIC_APP_URL", env.str("PUBLIC_API_URL", "http://localhost:5173")
    ).rstrip("/")

    DJOSER = {
        "PASSWORD_RESET_SHOW_EMAIL_NOT_FOUND": False,
        "USERNAME_RESET_SHOW_EMAIL_NOT_FOUND": False,
        "LOGOUT_ON_PASSWORD_CHANGE": True,
        # After "#", so that the token never reaches a server log
        "PASSWORD_RESET_CONFIRM_URL": "auth/reset-password#{uid}/{token}",
        "EMAIL_FRONTEND_PROTOCOL": PUBLIC_APP_URL.partition("://")[0],
        "EMAIL_FRONTEND_DOMAIN": PUBLIC_APP_URL.partition("://")[2],
        "EMAIL_FRONTEND_SITE_NAME": SITE_NAME,
        "SEND_CONFIRMATION_EMAIL": False,
        "ACTIVATION_URL": "activate/{uid}/{token}",
        "SEND_ACTIVATION_EMAIL": False,
        "TOKEN_MODEL": None,  # use simplejwt, not DRF opaque tokens
        "SERIALIZERS": {
            "current_user": "papadapi.users.serializers.UserMEApiSerializer",
            "user": "papadapi.users.serializers.UserMEApiSerializer",
            "user_delete": "papadapi.users.serializers.DeleteAccountSerializer",
        },
    }

    # ── DRF ───────────────────────────────────────────────────────────────────

    REST_FRAMEWORK = {
        "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
        "PAGE_SIZE": env.int("DJANGO_PAGINATION_LIMIT", 10),
        "DATETIME_FORMAT": "%Y-%m-%dT%H:%M:%S%z",
        "DEFAULT_RENDERER_CLASSES": (
            "rest_framework.renderers.JSONRenderer",
            "rest_framework.renderers.BrowsableAPIRenderer",
        ),
        "DEFAULT_PARSER_CLASSES": PARSERS,
        "DEFAULT_PERMISSION_CLASSES": [
            "rest_framework.permissions.IsAuthenticated",
        ],
        "DEFAULT_AUTHENTICATION_CLASSES": (
            "rest_framework_simplejwt.authentication.JWTAuthentication",
        ),
        "DEFAULT_THROTTLE_CLASSES": [
            "papadapi.common.throttling.ReadThrottle",
            "papadapi.common.throttling.WriteThrottle",
        ],
        "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    }

    # ── OpenAPI (drf-spectacular) ─────────────────────────────────────────────

    SPECTACULAR_SETTINGS = {
        "TITLE": "papadam API",
        "DESCRIPTION": "Participatory Archive for Participatory Action",
        "VERSION": "1.0.0",
        "SERVE_INCLUDE_SCHEMA": False,
        "COMPONENT_SPLIT_REQUEST": True,
    }

    # ── Voice notes from Telegram and WhatsApp; see archive/chats.py ──────────

    TELEGRAM_BOT_TOKEN = env.str("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_BOT_NAME = env.str("TELEGRAM_BOT_NAME", "").lstrip("@")
    TELEGRAM_API = env.str("TELEGRAM_API", "https://api.telegram.org")
    WHATSAPP_TOKEN = env.str("WHATSAPP_TOKEN", "")
    # The number as in wa.me/919876543210, and its id at Meta
    WHATSAPP_NUMBER = env.str("WHATSAPP_NUMBER", "").lstrip("+")
    WHATSAPP_NUMBER_ID = env.str("WHATSAPP_NUMBER_ID", "")
    WHATSAPP_APP_SECRET = env.str("WHATSAPP_APP_SECRET", "")
    # A word that you make up and give to Meta once
    WHATSAPP_VERIFY_WORD = env.str("WHATSAPP_VERIFY_WORD", "")
    WHATSAPP_API = env.str("WHATSAPP_API", "https://graph.facebook.com/v23.0")

    # ── Storage ───────────────────────────────────────────────────────────────

    # ── Internal service key — shared by transcribe worker ───────────────────

    INTERNAL_SERVICE_KEY = env.str("INTERNAL_SERVICE_KEY", "")

    # ── Storage ───────────────────────────────────────────────────────────────

    STORAGES = {
        "default": {"BACKEND": "papadapi.common.storage.PrivateS3Storage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

    # Where the nightly backup goes; empty means no backup. See common/backup.py
    BACKUP_DIR = env.str("BACKUP_DIR", "")

    STORAGE_TYPE = env.str("PAPAD_FILE_STORAGE_TYPE")
    # A file link works for one to two times this long. Longer than a recording,
    # or playback stops when the listener jumps to another place.
    FILE_LINK_SECONDS = env.int("FILE_LINK_SECONDS", 2 * 60 * 60)
    # The door may fetch the files of the storage itself, after Django has checked the
    # link. Only for deploy/Caddyfile: another proxy would give people empty files.
    FILES_THROUGH_PROXY = env.bool("FILES_THROUGH_PROXY", False)
    AWS_DEFAULT_ACL = None  # the bucket is private; see common/files.py
    AWS_S3_FILE_OVERWRITE = False
    AWS_STORAGE_BUCKET_NAME = env.str("PAPAD_STORAGE_BUCKET_NAME")

    if STORAGE_TYPE == "minio":
        AWS_ACCESS_KEY_ID = env.str("MINIO_ROOT_USER")
        AWS_SECRET_ACCESS_KEY = env.str("MINIO_ROOT_PASSWORD")
        AWS_S3_ENDPOINT_URL = env.str("MINIO_S3_ENDPOINT_URL")
    else:
        AWS_ACCESS_KEY_ID = env.str("AWS_S3_ACCESS_KEY")
        AWS_S3_SECURE_URLS = True
        AWS_SECRET_ACCESS_KEY = env.str("AWS_S3_SECRET_KEY")
        AWS_S3_ENDPOINT_URL = env.str("AWS_S3_ENDPOINT_URL")
        AWS_S3_REGION_NAME = env.str("AWS_S3_REGION_NAME")
