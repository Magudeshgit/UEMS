from django.conf import settings
from django.db import transaction
from datetime import timedelta
from django.utils import timezone

from identity.models import EmailLog, EmailQuota, EmailQuotaReservation


def reserve_recipient_attempt(notification_id, *, max_attempts=5):
    """Atomically reserve one recipient against the provider's local-day cap.

    Reservations are intentionally not returned after transport errors because
    an SMTP disconnect can happen after the provider accepted the message.
    This conservative count prevents retry ambiguity from exceeding the cap.
    """
    now = timezone.now()
    with transaction.atomic():
        email_log = EmailLog.objects.select_for_update().filter(
            notification_id=notification_id,
            status__in=("queued", "retrying"),
            attempt_count__lt=max_attempts,
        ).first()
        if email_log is None:
            return False, "not_eligible"
        quota, _ = EmailQuota.objects.get_or_create(pk=1)
        quota = EmailQuota.objects.select_for_update().get(pk=quota.pk)
        limit = int(getattr(settings, "SMTP_DAILY_RECIPIENT_LIMIT", 500))
        cutoff = now - timedelta(hours=24)
        EmailQuotaReservation.objects.filter(created_at__lt=cutoff).delete()
        if EmailQuotaReservation.objects.filter(created_at__gte=cutoff).count() >= limit:
            email_log.status = "retrying"
            email_log.last_error = "Daily SMTP recipient limit reached."
            email_log.save(update_fields=["status", "last_error", "updated_at"])
            return False, "daily_limit"
        EmailQuotaReservation.objects.create()
        quota.save(update_fields=["updated_at"])
        email_log.status = "sending"
        email_log.attempt_count += 1
        email_log.last_error = ""
        email_log.save(update_fields=["status", "attempt_count", "last_error", "updated_at"])
        return True, "reserved"
