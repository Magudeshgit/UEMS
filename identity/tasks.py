from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from identity.models import EmailLog, Notification


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=5, rate_limit="30/m")
def deliver_notification(self, notification_id):
    notification = Notification.objects.get(pk=notification_id)
    email_log = notification.email_log
    if email_log.status == "sent":
        return "sent"
    email_log.status = "sending"
    email_log.attempt_count += 1
    email_log.last_error = ""
    email_log.save(update_fields=["status", "attempt_count", "last_error", "updated_at"])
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
        email_log.status = "retrying"
        email_log.last_error = str(exc)[:2000]
        email_log.save(update_fields=["status", "last_error", "updated_at"])
        raise
    email_log.status = "sent"
    email_log.sent_at = timezone.now()
    email_log.save(update_fields=["status", "sent_at", "updated_at"])
    return "sent"


@shared_task(rate_limit="10/m")
def retry_pending_notifications():
    ids = EmailLog.objects.filter(status__in=("queued", "retrying")).values_list("notification_id", flat=True)[:100]
    return sum(bool(deliver_notification.delay(notification_id)) for notification_id in ids)
