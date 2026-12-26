from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db.models import F, Q
from django.template.loader import render_to_string
from django.utils import timezone

from identity.models import EmailLog, Notification

MAX_NOTIFICATION_ATTEMPTS = 5


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=MAX_NOTIFICATION_ATTEMPTS - 1, rate_limit=settings.CELERY_TASK_RATE_LIMIT)
def deliver_notification(self, notification_id):
    notification = Notification.objects.get(pk=notification_id)
    claimed = EmailLog.objects.filter(
        notification_id=notification_id,
        status__in=("queued", "retrying"),
        attempt_count__lt=MAX_NOTIFICATION_ATTEMPTS,
    ).update(
        status="sending",
        attempt_count=F("attempt_count") + 1,
        last_error="",
        updated_at=timezone.now(),
    )
    if not claimed:
        current = EmailLog.objects.filter(notification_id=notification_id).values_list("status", flat=True).first()
        return current or "missing"

    email_log = EmailLog.objects.get(notification_id=notification_id)
    try:
        html = render_to_string(notification.template, notification.context)
        message = EmailMultiAlternatives(
            subject=notification.context.get("subject", "MCET UEMS Notification"),
            body=notification.context.get("text", "Please view this message in an HTML capable email client."),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[notification.recipient_email],
        )
        message.attach_alternative(html, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:
        terminal = email_log.attempt_count >= MAX_NOTIFICATION_ATTEMPTS
        EmailLog.objects.filter(pk=email_log.pk).update(
            status="failed" if terminal else "retrying",
            last_error=str(exc)[:2000],
            updated_at=timezone.now(),
        )
        if terminal:
            return "failed"
        raise
    EmailLog.objects.filter(pk=email_log.pk).update(
        status="sent",
        sent_at=timezone.now(),
        updated_at=timezone.now(),
    )
    return "sent"


@shared_task(rate_limit="10/m")
def retry_pending_notifications():
    stale_cutoff = timezone.now() - timedelta(minutes=2)
    ids = list(
        EmailLog.objects.filter(
            attempt_count__lt=MAX_NOTIFICATION_ATTEMPTS,
        )
        .filter(
            Q(status="retrying", updated_at__lte=stale_cutoff)
            | Q(status="queued", updated_at__lte=stale_cutoff)
        )
        .order_by("updated_at")
        .values_list("notification_id", flat=True)[:100]
    )
    return sum(bool(deliver_notification.delay(notification_id)) for notification_id in ids)
