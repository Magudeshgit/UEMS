from datetime import timedelta
import threading
from concurrent.futures import ThreadPoolExecutor

from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from unittest.mock import patch

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationInvite, RegistrationMember, RegistrationRequest, Team
from participate.services.team_registration import create_team_request, invite_token
from provision.models import RegistrationConfiguration, TeamConfiguration
from provision.tests.factories import make_event, make_round


class TeamInviteConversionTests(TestCase):
    def setUp(self):
        owner = make_user("p26-owner@example.test")
        self.event = make_event(owner, name="P26 Event")
        self.event.status = "PUBLISHED"
        self.event.save(update_fields=["status"])
        self.round = make_round(self.event)
        team_config = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Teams", min_team_size=2, max_team_size=3,
            creator=owner,
        )
        self.config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(minutes=1),
            registration_end=timezone.now() + timedelta(hours=2), max_participants=1,
            team_configuration=team_config,
        )
        self.leader = make_user("p26-leader@example.test", profile="internal", verified=True)

    def make_request(self, emails):
        return create_team_request(self.leader, self.round, "P26 Team", emails).request

    def accept(self, invite, email):
        return make_user(email, profile="internal", verified=True)

    def test_all_invites_accepted_create_one_team_registration_and_members(self):
        request = self.make_request(["one@example.test", "two@example.test"])
        from participate.services.team_registration import respond_to_invite
        users = []
        for invite in request.invites.all():
            user = self.accept(invite, invite.email)
            users.append(user)
            result = respond_to_invite(invite_token(invite), user, accept=True)
            self.assertTrue(result.allowed, result.reason)
        request.refresh_from_db()
        self.assertEqual(request.status, RegistrationRequest.Status.CONVERTED)
        self.assertEqual(Registration.objects.filter(round=self.round).count(), 1)
        self.assertEqual(RegistrationMember.objects.filter(round=self.round).count(), 3)
        self.assertEqual(Team.objects.count(), 1)
        self.assertEqual(request.registration.team.team_lead, self.leader)

    def test_declined_invite_prevents_conversion_until_replaced_or_revoked(self):
        request = self.make_request(["one@example.test"])
        invite = request.invites.get()
        user = self.accept(invite, invite.email)
        from participate.services.team_registration import respond_to_invite
        result = respond_to_invite(invite_token(invite), user, accept=False)
        self.assertTrue(result.allowed)
        self.assertEqual(Registration.objects.count(), 0)
        self.assertEqual(RegistrationRequest.objects.get(pk=request.pk).status, RegistrationRequest.Status.PENDING)

    def test_full_round_cancels_request_with_capacity_reason(self):
        request = self.make_request(["one@example.test"])
        Registration.objects.create(round=self.round, registrar=make_user("already-in@example.test"))
        invite = request.invites.get()
        user = self.accept(invite, invite.email)
        from participate.services.team_registration import respond_to_invite
        result = respond_to_invite(invite_token(invite), user, accept=True)
        self.assertFalse(result.allowed)
        self.assertIn("capacity", result.reason.lower())
        request.refresh_from_db()
        self.assertEqual(request.status, RegistrationRequest.Status.CANCELLED)
        self.assertEqual(Registration.objects.filter(round=self.round).count(), 1)

    def test_closed_window_expires_pending_request_with_close_time(self):
        request = self.make_request(["one@example.test"])
        self.config.registration_end = timezone.now() - timedelta(minutes=1)
        self.config.save(update_fields=["registration_end"])
        invite = request.invites.get()
        user = self.accept(invite, invite.email)
        from participate.services.team_registration import respond_to_invite
        result = respond_to_invite(invite_token(invite), user, accept=True)
        self.assertFalse(result.allowed)
        self.assertIn("closed", result.reason.lower())
        request.refresh_from_db()
        self.assertEqual(request.status, RegistrationRequest.Status.EXPIRED)
        self.assertEqual(Registration.objects.count(), 0)

    def test_already_registered_invitee_cannot_confirm_a_team(self):
        request = self.make_request(["one@example.test"])
        invite = request.invites.get()
        user = self.accept(invite, invite.email)
        Registration.objects.create(round=self.round, registrar=user)
        from participate.services.team_registration import respond_to_invite
        result = respond_to_invite(invite_token(invite), user, accept=True)
        self.assertFalse(result.allowed)
        self.assertEqual(Registration.objects.filter(round=self.round).count(), 1)
        request.refresh_from_db()
        self.assertEqual(request.status, RegistrationRequest.Status.PENDING)

    def test_confirmed_member_has_other_pending_invites_declined(self):
        request = self.make_request(["one@example.test"])
        other_leader = make_user("p26-other-leader@example.test", profile="internal", verified=True)
        other_request = create_team_request(other_leader, self.round, "Other Team", ["one@example.test"]).request
        invite = request.invites.get()
        other_invite = other_request.invites.get()
        user = self.accept(invite, invite.email)
        # Both invite rows address the same verified account; accept the first team.
        from participate.services.team_registration import respond_to_invite
        result = respond_to_invite(invite_token(invite), user, accept=True)
        self.assertTrue(result.converted)
        other_invite.refresh_from_db()
        self.assertEqual(other_invite.status, RegistrationInvite.Status.DECLINED)

    def test_accept_view_is_post_only(self):
        request = self.make_request(["one@example.test"])
        invite = request.invites.get()
        user = self.accept(invite, invite.email)
        self.client.force_login(user)
        url = reverse("respond_registration_invite", kwargs={"token": invite_token(invite)})
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"action": "accept"}).status_code, 201)


class ConcurrentTeamConversionTests(TransactionTestCase):
    reset_sequences = True

    @patch("identity.tasks.deliver_notification.delay")
    def test_two_teams_finishing_for_one_seat_confirm_only_one(self, _dispatch):
        owner = make_user("p26-race-owner@example.test")
        event = make_event(owner, name="P26 Race Event")
        event.status = "PUBLISHED"
        event.save(update_fields=["status"])
        round_obj = make_round(event)
        team_config = TeamConfiguration.objects.create(
            event=event, team_configuration_name="Teams", min_team_size=2, max_team_size=2, creator=owner,
        )
        RegistrationConfiguration.objects.create(
            round=round_obj, registration_start=timezone.now() - timedelta(minutes=1),
            registration_end=timezone.now() + timedelta(hours=1), max_participants=1,
            team_configuration=team_config,
        )
        requests = []
        for index in range(2):
            leader = make_user(f"p26-race-leader-{index}@example.test", profile="internal", verified=True)
            member_email = f"p26-race-member-{index}@example.test"
            request = create_team_request(leader, round_obj, f"Race Team {index}", [member_email]).request
            member = make_user(member_email, profile="internal", verified=True)
            invite = request.invites.get()
            requests.append((invite_token(invite), member.pk))
        barrier = threading.Barrier(2)

        def finish(item):
            token, user_id = item
            close_old_connections()
            from identity.models import CustomUser
            from participate.services.team_registration import respond_to_invite
            try:
                barrier.wait()
                user = CustomUser.objects.get(pk=user_id)
                return respond_to_invite(token, user, accept=True).converted
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            converted = list(pool.map(finish, requests))
        self.assertEqual(sum(converted), 1)
        self.assertEqual(Registration.objects.filter(round=round_obj).count(), 1)
        self.assertEqual(RegistrationRequest.objects.filter(round=round_obj, status=RegistrationRequest.Status.CANCELLED).count(), 1)
