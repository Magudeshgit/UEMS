from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from identity.models import Notification
from identity.tests.factories import make_user
from participate.models import RegistrationRequest
from participate.services.team_registration import create_team_request, invite_token, respond_to_invite
from participate.tasks import expire_registration_requests, remind_registration_closing
from provision.models import RegistrationConfiguration, TeamConfiguration
from provision.tests.factories import make_event, make_round


class RegistrationNotificationTests(TestCase):
    def setUp(self):
        self.owner = make_user("p27-owner@example.test")
        self.event = make_event(self.owner, name="P27 Event")
        self.round = make_round(self.event)
        team_config = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Teams", min_team_size=2,
            max_team_size=3, creator=self.owner,
        )
        self.config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(minutes=2),
            registration_end=timezone.now() + timedelta(hours=48), max_participants=5,
            team_configuration=team_config,
        )
        self.leader = make_user("p27-leader@example.test", profile="internal", verified=True)

    def test_request_notifies_leader_and_invitees(self):
        result = create_team_request(
            self.leader, self.round, "Team", ["one@example.test", "two@example.test"],
        )
        self.assertTrue(result.allowed)
        self.assertSetEqual(
            set(Notification.objects.values_list("recipient_email", flat=True)),
            {self.leader.email, "one@example.test", "two@example.test"},
        )
        self.assertEqual(Notification.objects.filter(context__kind="team_invite").count(), 2)

    def test_acceptance_and_confirmation_notify_leader_and_members(self):
        request = create_team_request(self.leader, self.round, "Team", ["one@example.test"]).request
        one = make_user("one@example.test", profile="internal", verified=True)
        result = respond_to_invite(invite_token(request.invites.get()), one, accept=True)
        self.assertTrue(result.converted)
        notices = Notification.objects.filter(context__kind="team_registration")
        self.assertSetEqual(set(notices.values_list("recipient_email", flat=True)), {self.leader.email, one.email})

    def test_each_accept_and_decline_notifies_leader(self):
        request = create_team_request(
            self.leader, self.round, "Team", ["one@example.test", "two@example.test"],
        ).request
        one = make_user("one@example.test", profile="internal", verified=True)
        first = request.invites.get(email=one.email)
        self.assertTrue(respond_to_invite(invite_token(first), one, accept=True).allowed)
        two = make_user("two@example.test", profile="internal", verified=True)
        second = request.invites.get(email=two.email)
        self.assertTrue(respond_to_invite(invite_token(second), two, accept=False).allowed)
        self.assertTrue(Notification.objects.filter(
            recipient_email=self.leader.email, context__kind="team_invite_accepted",
        ).exists())
        self.assertTrue(Notification.objects.filter(
            recipient_email=self.leader.email, context__kind="team_invite_declined",
        ).exists())

    def test_expiry_job_twice_marks_request_once_and_dedupes_mail(self):
        request = create_team_request(self.leader, self.round, "Team", ["one@example.test"]).request
        self.config.registration_end = timezone.now() - timedelta(minutes=3)
        self.config.save(update_fields=["registration_end"])
        self.assertEqual(expire_registration_requests(), 1)
        self.assertEqual(expire_registration_requests(), 0)
        request.refresh_from_db()
        self.assertEqual(request.status, RegistrationRequest.Status.EXPIRED)
        expiry_notices = Notification.objects.filter(context__kind="team_request_expired")
        self.assertEqual(expiry_notices.count(), 1)
        self.assertIn("closed at", expiry_notices.get().context["body"].lower())

    def test_closing_reminder_is_deduped_when_task_runs_twice(self):
        request = create_team_request(self.leader, self.round, "Team", ["one@example.test"]).request
        self.config.registration_end = timezone.now() + timedelta(hours=20)
        self.config.save(update_fields=["registration_end"])
        self.assertEqual(remind_registration_closing(), 1)
        self.assertEqual(remind_registration_closing(), 0)
        self.assertTrue(Notification.objects.filter(
            dedupe_key=f"team-request:{request.pk}:closing-24h",
        ).exists())
