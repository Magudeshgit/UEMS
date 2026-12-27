import logging

from django.conf import settings
from django.core.mail import mail_admins


class SafeRequestFormatter(logging.Formatter):
    def format(self, record):
        return f"{record.levelname} django.request: Request failed; inspect the application with a protected request identifier."


class SafeAdminEmailHandler(logging.Handler):
    """Email a generic alert without forwarding request or exception details."""

    def emit(self, record):
        if not settings.ADMINS:
            return
        try:
            mail_admins(
                subject="UEMS application error",
                message="An application error occurred. Check the service journal using the event timestamp.",
                fail_silently=True,
            )
        except Exception:
            self.handleError(record)
