"""Durable notification queue and email delivery service."""
import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from identity.models import EmailLog, Notification

logger = logging.getLogger(__name__)


def notify(user_or_email, template, context, dedupe_key):
    user = user_or_email if hasattr(user_or_email, "email") else None
    recipient = user.email if user else str(user_or_email)
    with transaction.atomic():
        notification, created = Notification.objects.get_or_create(
            dedupe_key=dedupe_key,
            defaults={"user": user, "recipient_email": recipient, "template": template, "context": context},
        )
        EmailLog.objects.get_or_create(notification=notification)
        if created:
            def enqueue(notification_id=notification.pk):
                try:
                    from identity.tasks import deliver_notification
                    deliver_notification.delay(notification_id)
                except Exception:
                    # The database record remains available to the beat retry task.
                    EmailLog.objects.filter(notification_id=notification_id).update(
                        status="retrying", last_error="Task dispatch failed."
                    )
                    logger.exception("Notification dispatch failed for notification %s", notification_id)
            transaction.on_commit(enqueue)
    return notification
