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
        with patch("identity.tasks.deliver_notification.delay", side_effect=RuntimeError("broker down")):
            with self.captureOnCommitCallbacks(execute=True):
                item = notify(user, "identity/email/verification_email.html", {}, "verify:fail")
        log = EmailLog.objects.get(notification=item)
        self.assertEqual(log.status, "retrying")
        self.assertIn("Task dispatch failed", log.last_error)

    def test_smtp_failure_is_logged_for_retry_and_caps_at_failed(self):
        from identity.tasks import MAX_NOTIFICATION_ATTEMPTS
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
        self.assertEqual(log.last_error, "SMTP delivery failed; retry scheduled.")
        self.assertNotIn("smtp-retry@example.test", log.last_error)
        # Final attempt marks terminal failed instead of infinite retrying.
        EmailLog.objects.filter(pk=log.pk).update(attempt_count=MAX_NOTIFICATION_ATTEMPTS - 1, status="retrying")
        with override_settings(EMAIL_BACKEND="identity.tests.test_p1_5_notifications.FailingEmailBackend"):
            result = deliver_notification.run(item.pk)
        self.assertEqual(result, "failed")
        log.refresh_from_db()
        self.assertEqual(log.status, "failed")
        self.assertEqual(log.attempt_count, MAX_NOTIFICATION_ATTEMPTS)
        self.assertEqual(log.last_error, "SMTP delivery failed after maximum attempts.")

    def test_retry_pending_ignores_fresh_queued_and_failed_rows(self):
        from datetime import timedelta
        from django.utils import timezone
        from identity.tasks import retry_pending_notifications
        user = make_user("retry-scan@example.test")
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                fresh = notify(user, "identity/email/verification_email.html", {}, "verify:fresh")
                stale = notify(user, "identity/email/verification_email.html", {}, "verify:stale")
                failed = notify(user, "identity/email/verification_email.html", {}, "verify:failed")
        old_time = timezone.now() - timedelta(minutes=5)
        EmailLog.objects.filter(notification=stale).update(status="retrying", updated_at=old_time)
        EmailLog.objects.filter(notification=failed).update(status="failed", attempt_count=5, updated_at=old_time)
        with patch("identity.tasks.deliver_notification.delay", return_value=True) as dispatch:
            count = retry_pending_notifications()
        self.assertEqual(count, 1)
        dispatch.assert_called_once_with(stale.pk)
        self.assertEqual(EmailLog.objects.get(notification=fresh).status, "queued")

    def test_validate_token_enforces_purpose_and_ttl(self):
        from identity.helpers import generate_token, validate_token
        invite_tok = generate_token({"user_invitation_uuid": "abc"}, purpose="invite")
        self.assertIsNone(validate_token(invite_tok, expected_purpose="verification"))
        self.assertIsNotNone(validate_token(invite_tok, expiration=60 * 60 * 24 * 7, expected_purpose="invite"))
        verify_tok = generate_token({"user_id": 1}, purpose="verification")
        self.assertIsNone(validate_token(verify_tok, expected_purpose="invite"))
        self.assertIsNotNone(validate_token(verify_tok, expiration=60 * 60 * 24, expected_purpose="verification"))

    def test_jury_invite_email_renders_panel_round_and_window(self):
        from django.template.loader import render_to_string
        from provision.models import JuryPanelConfiguration
        from provision.tests.factories import make_event, make_round
        from orchestrate.email_helper import send_jury_invitation_email
        owner = make_user("jury-mail-owner@example.test")
        juror = make_user("jury-mail-member@example.test")
        event = make_event(owner, name="Mail Event")
        round_obj = make_round(event, name="Final Pitch")
        panel = JuryPanelConfiguration.objects.create(
            round=round_obj, jury_panel_name="Finals Jury",
            judging_window_start=round_obj.round_start, judging_window_end=round_obj.round_end,
            creator=owner,
        )
        panel.juries.add(juror)
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                send_jury_invitation_email([juror], panel)
        note = Notification.objects.get(recipient_email=juror.email)
        rendered = render_to_string(note.template, note.context)
        self.assertIn(juror.get_full_name(), rendered)
        self.assertIn("Final Pitch", rendered)
        self.assertNotIn("<strong>Judging Window Start:</strong> &nbsp;–", rendered)

    def test_sqlite_writer_options_and_invite_template_ttl(self):
        from django.conf import settings
        from django.template.loader import render_to_string
        opts = settings.DATABASES["default"]["OPTIONS"]
        self.assertEqual(opts.get("transaction_mode"), "IMMEDIATE")
        self.assertEqual(opts.get("timeout"), 20)
        self.assertIn("WAL", opts.get("init_command", ""))
        invite_html = render_to_string("identity/email/invite_user_email.html", {
            "invite_link": "http://example.test/invite", "event_name": "E",
            "invited_by": "Owner", "email": "u@example.test", "invite_type": "Jury",
        })
        self.assertIn("7 days", invite_html)
        self.assertNotIn("3 days", invite_html)

    def test_email_log_failed_status_passes_model_validation(self):
        user = make_user("emaillog-failed@example.test")
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                item = notify(user, "identity/email/verification_email.html", {}, "verify:model-failed")
        log = EmailLog.objects.get(notification=item)
        log.status = "failed"
        log.full_clean()

    def test_verification_onboarding_and_password_reset_queue_through_notify(self):
        from identity.helpers import send_verification_email
        from identity.invitedonboard import send_onboarding_invitations
        from identity.views import QueuedPasswordResetForm
        from provision.models import JuryPanelConfiguration
        from provision.tests.factories import make_event, make_round
        owner = make_user("queue-owner@example.test")
        event = make_event(owner, name="Queue Event")
        round_obj = make_round(event, name="Queue Round")
        panel = JuryPanelConfiguration.objects.create(
            round=round_obj, jury_panel_name="Queue Panel",
            judging_window_start=round_obj.round_start, judging_window_end=round_obj.round_end,
            creator=owner,
        )
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                send_verification_email(owner)
                send_onboarding_invitations(["new-juror@example.test"], event, JuryPanelConfiguration, panel.pk, "Jury Panel Member")
                form = QueuedPasswordResetForm({"email": owner.email})
                self.assertTrue(form.is_valid())
                form.save(
                    use_https=False,
                    subject_template_name="registration/password_reset_subject.txt",
                    email_template_name="identity/email/forgot_password_text.html",
                    html_email_template_name="identity/email/forgot_password_email.html",
                    domain_override="example.test",
                )
        self.assertTrue(Notification.objects.filter(template="identity/email/verification_email.html", recipient_email=owner.email).exists())
        self.assertTrue(Notification.objects.filter(template="identity/email/invite_user_email.html", recipient_email="new-juror@example.test").exists())
        self.assertTrue(Notification.objects.filter(template="identity/email/forgot_password_email.html", recipient_email=owner.email).exists())

    def test_failed_email_log_passes_model_validation_and_existing_mail_uses_notify(self):
        from identity.helpers import send_verification_email
        from identity.invitedonboard import send_onboarding_invitations
        from identity.views import QueuedPasswordResetForm
        from provision.models import JuryPanelConfiguration
        from provision.tests.factories import make_event, make_round
        user = make_user("mail-e2e@example.test")
        owner = make_user("mail-owner@example.test")
        event = make_event(owner, name="Mail E2E")
        round_obj = make_round(event)
        panel = JuryPanelConfiguration.objects.create(
            round=round_obj, jury_panel_name="E2E Panel",
            judging_window_start=round_obj.round_start, judging_window_end=round_obj.round_end,
            creator=owner,
        )
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                send_verification_email(user)
                send_onboarding_invitations(["invitee@example.test"], event, JuryPanelConfiguration, panel.pk, "Jury Panel Member")
                QueuedPasswordResetForm({"email": user.email}).send_mail(
                    "registration/password_reset_subject.txt",
                    "identity/email/forgot_password_text.html",
                    {"user": user, "protocol": "http", "domain": "example.test", "site_name": "UEMS", "uid": "uid", "token": "tok", "request_time": "now"},
                    "from@example.test",
                    user.email,
                    html_email_template_name="identity/email/forgot_password_email.html",
                )
        self.assertEqual(Notification.objects.count(), 3)
        log = EmailLog.objects.first()
        log.status = "failed"
        log.full_clean()

    def test_failed_status_is_valid_model_choice_and_flows_use_notify(self):
        from django.test import Client
        from django.urls import reverse
        from identity.helpers import send_verification_email
        from identity.invitedonboard import send_onboarding_invitations
        from identity.models import AccessControlMap
        from provision.tests.factories import make_event
        user = make_user("flow-notify@example.test")
        owner = make_user("flow-owner@example.test")
        event = make_event(owner, name="Notify Flow")
        aclmap = AccessControlMap.objects.create(name="Map", creator=owner)
        with patch("identity.tasks.deliver_notification.delay"):
            with self.captureOnCommitCallbacks(execute=True):
                send_verification_email(user)
                send_onboarding_invitations(["invitee@example.test"], event, AccessControlMap, aclmap.pk, "Event Organizing Member")
                client = Client()
                response = client.post(reverse("password_reset"), {"email": user.email})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Notification.objects.filter(recipient_email=user.email, dedupe_key__startswith="verification:").exists())
        self.assertTrue(Notification.objects.filter(recipient_email="invitee@example.test", dedupe_key__startswith="invitation:").exists())
        self.assertTrue(Notification.objects.filter(recipient_email=user.email, dedupe_key__startswith="password-reset:").exists())
        # Verify "failed" passes EmailLog.full_clean().
        log = EmailLog.objects.first()
        log.status = "failed"
        log.full_clean()
