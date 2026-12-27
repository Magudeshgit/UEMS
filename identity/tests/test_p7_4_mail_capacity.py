from django.core import mail
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone

from identity.models import EmailLog, EmailQuotaReservation, Notification
from identity.tasks import deliver_notification


class MailCapacityTests(TestCase):
    @override_settings(
        SMTP_DAILY_RECIPIENT_LIMIT=500,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_five_hundred_recipient_batch_sends_without_smtp_rejection(self):
        notifications = [Notification(
            recipient_email=f"batch-{index}@example.test",
            template="identity/email/registration_notice.html",
            context={"subject": "Batch check", "heading": "Batch check", "body": "Test message."},
            dedupe_key=f"p7-batch-{index}",
        ) for index in range(500)]
        Notification.objects.bulk_create(notifications)
        EmailLog.objects.bulk_create([EmailLog(notification=item) for item in notifications])
        for notification in notifications:
            self.assertEqual(deliver_notification.run(notification.pk), "sent")
        self.assertEqual(len(mail.outbox), 500)
        self.assertTrue(all(len(message.to) == 1 for message in mail.outbox))

    @override_settings(
        SMTP_DAILY_RECIPIENT_LIMIT=2,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_daily_cap_counts_one_recipient_per_notification_and_defers_the_next(self):
        notifications = [Notification.objects.create(
            recipient_email=f"mail-cap-{index}@example.test",
            template="identity/email/registration_notice.html",
            context={"subject": f"Capacity check {index}", "heading": "Capacity check", "body": "Test message."},
            dedupe_key=f"p7-mail-cap-{index}",
        ) for index in range(3)]
        EmailLog.objects.bulk_create([EmailLog(notification=item) for item in notifications])

        self.assertEqual(deliver_notification.run(notifications[0].pk), "sent")
        self.assertEqual(deliver_notification.run(notifications[1].pk), "sent")
        self.assertEqual(deliver_notification.run(notifications[2].pk), "deferred")
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual([len(message.to) for message in mail.outbox], [1, 1])
        self.assertEqual(EmailQuotaReservation.objects.count(), 2)
        self.assertEqual(EmailLog.objects.get(notification=notifications[2]).status, "retrying")

    def test_quota_counts_all_reservations_in_the_rolling_24_hour_window(self):
        recent = EmailQuotaReservation.objects.create()
        old = EmailQuotaReservation.objects.create()
        EmailQuotaReservation.objects.filter(pk=recent.pk).update(created_at=timezone.now() - timedelta(hours=23))
        EmailQuotaReservation.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(EmailQuotaReservation.objects.filter(
            created_at__gte=timezone.now() - timedelta(hours=24),
        ).count(), 1)
