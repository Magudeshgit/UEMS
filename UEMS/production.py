"""Production settings for Ubuntu/Nginx/systemd deployments.

Keep local development settings separate. Required values are supplied by the
systemd EnvironmentFile, never by this module or source control.
"""
import os
import re
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured
from django.conf import global_settings

from .settings import *  # noqa: F403


DEBUG = False


def _required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} must be set for production.")
    return value


SECRET_KEY = _required("DJANGO_SECRET_KEY")
CELERY_TASK_RATE_LIMIT = _required("CELERY_TASK_RATE_LIMIT")
if not re.fullmatch(r"[1-9][0-9]*/(?:s|m|h)", CELERY_TASK_RATE_LIMIT):
    raise ImproperlyConfigured("CELERY_TASK_RATE_LIMIT must use a positive per-second, per-minute, or per-hour value.")
SMTP_DAILY_RECIPIENT_LIMIT = int(os.getenv("SMTP_DAILY_RECIPIENT_LIMIT", "500"))
if SMTP_DAILY_RECIPIENT_LIMIT < 1:
    raise ImproperlyConfigured("SMTP_DAILY_RECIPIENT_LIMIT must be positive.")
EMAIL_HOST = _required("EMAIL_HOST")
EMAIL_HOST_USER = _required("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = _required("SMTP_PASS")
DEFAULT_FROM_EMAIL = _required("DEFAULT_FROM_EMAIL")
ENDPOINT_URL = _required("ENDPOINT_URL")
R2_ACCESS_KEY_ID = _required("R2_ACCESS_KEY_ID")
R2_SECRET_KEY = _required("R2_SECRET_KEY")
ALLOWED_HOSTS = [value.strip() for value in _required("DJANGO_ALLOWED_HOSTS").split(",") if value.strip()]
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must list explicit hostnames.")

CSRF_TRUSTED_ORIGINS = [
    value.strip() for value in _required("DJANGO_CSRF_TRUSTED_ORIGINS").split(",") if value.strip()
]
BASE_URL = _required("DJANGO_BASE_URL").rstrip("/")
parsed_base_url = urlparse(BASE_URL)
if parsed_base_url.scheme != "https" or not parsed_base_url.hostname:
    raise ImproperlyConfigured("DJANGO_BASE_URL must be an https URL.")
if parsed_base_url.hostname not in ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_BASE_URL host must be included in DJANGO_ALLOWED_HOSTS.")

database_value = Path(_required("DJANGO_DATABASE_PATH")).expanduser()
if not database_value.is_absolute():
    raise ImproperlyConfigured("DJANGO_DATABASE_PATH must be an absolute local-disk path.")
DATABASE_PATH = database_value.resolve()
if DATABASE_PATH == BASE_DIR or BASE_DIR in DATABASE_PATH.parents:  # noqa: F405
    raise ImproperlyConfigured("DJANGO_DATABASE_PATH must be outside the application code directory.")
DATABASES = {  # noqa: F405
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATABASE_PATH,
        "TEST": {"NAME": str(DATABASE_PATH.with_name("test_" + DATABASE_PATH.name))},
        "OPTIONS": {
            "transaction_mode": "IMMEDIATE",
            "timeout": int(os.getenv("DJANGO_SQLITE_TIMEOUT", "30")),
            "init_command": "PRAGMA journal_mode=WAL;",
        },
    },
}

MEDIA_ROOT = Path(os.getenv("DJANGO_MEDIA_ROOT", "/var/lib/uems/media"))
if not MEDIA_ROOT.is_absolute() or MEDIA_ROOT.resolve() == BASE_DIR or BASE_DIR in MEDIA_ROOT.resolve().parents:  # noqa: F405
    raise ImproperlyConfigured("DJANGO_MEDIA_ROOT must be outside the application code directory.")

STATIC_URL = "/static/"
STATIC_ROOT = Path(os.getenv("DJANGO_STATIC_ROOT", str(BASE_DIR / "staticfiles")))  # noqa: F405
STORAGES = {
    **deepcopy(global_settings.STORAGES),
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MIDDLEWARE = list(MIDDLEWARE)  # noqa: F405
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

ADMINS = []
for entry in os.getenv("DJANGO_ADMINS", "").split(","):
    if not entry.strip():
        continue
    parts = entry.split("|", 1)
    if len(parts) != 2 or not all(part.strip() for part in parts):
        raise ImproperlyConfigured("DJANGO_ADMINS entries must use Name|email format.")
    ADMINS.append((parts[0].strip(), parts[1].strip()))
if not ADMINS:
    raise ImproperlyConfigured("DJANGO_ADMINS must include at least one alert recipient.")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "safe"},
        "admin_email": {
            "class": "UEMS.logging.SafeAdminEmailHandler",
            "level": "ERROR",
        },
        "safe_request": {
            "class": "logging.StreamHandler",
            "formatter": "safe_request",
        },
    },
    "formatters": {
        "safe": {"format": "{levelname} {name}: {message}", "style": "{"},
        "safe_request": {"()": "UEMS.logging.SafeRequestFormatter"},
    },
    "root": {"handlers": ["console"], "level": os.getenv("DJANGO_LOG_LEVEL", "INFO")},
    "loggers": {
        "django.request": {"handlers": ["safe_request", "admin_email"], "level": "ERROR", "propagate": False},
        "uems.health": {"handlers": ["console", "admin_email"], "level": "WARNING", "propagate": False},
    },
}
