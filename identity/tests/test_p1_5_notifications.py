from unittest.mock import patch

from django.db import transaction
from django.test import TestCase, override_settings

from identity.models import EmailLog, Notification
from identity.notifications import notify
from identity.tests.factories import make_user
from identity.tasks import deliver_notification
from django.core.mail.backends.base import BaseEmailBackend


class FailingEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise OSError("SMTP unavailable")


class NotificationServiceTests(TestCase):
    def test_same_dedupe_key_creates_one_notification_and_dispatch(self):
        user = make_user("notify@example.test")
        with patch("identity.tasks.deliver_notification.delay") as dispatch:
            with self.captureOnCommitCallbacks(execute=True):
                first = notify(user, "identity/email/verification_email.html", {"name": "Notify"}, "verify:1")
                second = notify(user, "identity/email/verification_email.html", {"name": "Notify"}, "verify:1")
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(EmailLog.objects.count(), 1)
        dispatch.assert_called_once_with(first.pk)

    def test_rolled_back_notification_is_not_written_or_dispatched(self):
        user = make_user("rollback-notify@example.test")
        with patch("identity.tasks.deliver_notification.delay") as dispatch:
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    notify(user, "identity/email/verification_email.html", {}, "verify:rollback")
                    raise RuntimeError("rollback")
        dispatch.assert_not_called()
        self.assertEqual(Notification.objects.count(), 0)

    def test_notification_failure_does_not_escape_request_service(self):
        user = make_user("smtp-fail@example.test")
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                item = notify(user, "identity/email/verification_email.html", {}, "verify:fail")
        self.assertEqual(EmailLog.objects.get(notification=item).status, "queued")

    def test_smtp_failure_is_logged_for_retry(self):
        user = make_user("smtp-retry@example.test")
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                item = notify(user, "identity/email/verification_email.html", {}, "verify:smtp-retry")
        with override_settings(EMAIL_BACKEND="identity.tests.test_p1_5_notifications.FailingEmailBackend"):
            with self.assertRaises(OSError):
                deliver_notification.run(item.pk)
        log = EmailLog.objects.get(notification=item)
        self.assertEqual(log.status, "retrying")
        self.assertEqual(log.attempt_count, 1)
        self.assertIn("SMTP unavailable", log.last_error)
