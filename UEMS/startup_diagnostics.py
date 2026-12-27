"""Bounded, non-destructive dependency checks for web process startup."""
import logging
import smtplib
import ssl
import threading
import time

from django.conf import settings


logger = logging.getLogger("uems.startup")
_checked = False


def _log_result(name, state, started, error=None):
    elapsed_ms = round((time.monotonic() - started) * 1000)
    if state == "connected":
        logger.info("Startup dependency %s: connected (%d ms).", name, elapsed_ms)
    elif state == "not configured":
        logger.warning("Startup dependency %s: not configured.", name)
    elif state == "incomplete configuration":
        logger.warning("Startup dependency %s: incomplete configuration.", name)
    else:
        # Keep exception messages out of logs; SDKs may include URLs or credentials.
        logger.warning("Startup dependency %s: unavailable (%s, %d ms).", name, error, elapsed_ms)


def _check_r2():
    started = time.monotonic()
    values = (
        getattr(settings, "ENDPOINT_URL", ""),
        getattr(settings, "R2_ACCESS_KEY_ID", ""),
        getattr(settings, "R2_SECRET_KEY", ""),
    )
    if not all(value and str(value).strip() for value in values):
        _log_result("r2", "not configured", started)
        return

    try:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "s3",
            endpoint_url=values[0],
            aws_access_key_id=values[1],
            aws_secret_access_key=values[2],
            config=Config(
                signature_version="v4",
                region_name="auto",
                connect_timeout=3,
                read_timeout=3,
                retries={"max_attempts": 0},
            ),
        )
        client.head_bucket(Bucket="uems")
    except Exception as exc:
        _log_result("r2", "unavailable", started, type(exc).__name__)
    else:
        _log_result("r2", "connected", started)


def _check_smtp():
    started = time.monotonic()
    host = getattr(settings, "EMAIL_HOST", "")
    username = getattr(settings, "EMAIL_HOST_USER", "")
    password = getattr(settings, "EMAIL_HOST_PASSWORD", "")
    if not host:
        _log_result("smtp", "not configured", started)
        return
    if not username and not password:
        _log_result("smtp", "not configured", started)
        return
    if not username or not password:
        _log_result("smtp", "incomplete configuration", started)
        return

    smtp = None
    try:
        port = int(getattr(settings, "EMAIL_PORT", 587))
        smtp = smtplib.SMTP(host, port, timeout=5)
        smtp.ehlo()
        if getattr(settings, "EMAIL_USE_TLS", False):
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
        if username and password:
            smtp.login(username, password)
    except Exception as exc:
        _log_result("smtp", "unavailable", started, type(exc).__name__)
    else:
        _log_result("smtp", "connected", started)
    finally:
        if smtp is not None:
            try:
                smtp.quit()
            except Exception:
                smtp.close()


def _check_celery():
    started = time.monotonic()
    connection = None
    try:
        from celery import current_app

        connection = current_app.connection_for_write()
        connection.ensure_connection(max_retries=0)
    except Exception as exc:
        _log_result("celery", "unavailable", started, type(exc).__name__)
    else:
        _log_result("celery", "connected", started)
    finally:
        if connection is not None:
            try:
                connection.release()
            except Exception:
                pass


def log_dependency_status():
    """Log one connection state per loaded web process, without sending mail."""
    global _checked
    if _checked:
        return
    _checked = True
    if settings.DEBUG and not logger.handlers:
        # Development settings do not configure an application logger; make the
        # connection results visible on the console even when the root level is
        # WARNING. Production uses its configured console handler instead.
        handler = logging.StreamHandler()
        handler.setLevel(logging.INFO)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    for name, check in (
        ("r2", _check_r2),
        ("smtp", _check_smtp),
        ("celery", _check_celery),
    ):
        threading.Thread(
            target=check,
            name=f"uems-startup-{name}",
            daemon=True,
        ).start()
