from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationInvite, RegistrationRequest, Team
from provision.models import RegistrationConfiguration, TeamConfiguration
from provision.tests.factories import make_event, make_round


class TeamRequestTests(TestCase):
    def setUp(self):
        self.owner = make_user("p25-owner@example.test")
        self.event = make_event(self.owner, name="P25 Event")
        self.event.status = "PUBLISHED"
        self.event.save(update_fields=["status"])
        self.round = make_round(self.event)
        self.team_config = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Teams", min_team_size=2, max_team_size=3,
            creator=self.owner,
        )
        self.reg_config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(minutes=1),
            registration_end=timezone.now() + timedelta(hours=2), max_participants=1,
            team_configuration=self.team_config,
        )
        self.leader = make_user("p25-leader@example.test", profile="internal", verified=True)
        self.client.force_login(self.leader)

    def create_url(self):
        return reverse("create_team_registration_request", kwargs={"round_id": self.round.pk})

    def test_request_does_not_create_team_registration_or_reserve_seat(self):
        response = self.client.post(self.create_url(), {
            "team_name": "Potential Team", "member_emails": "p25-one@example.test,p25-two@example.test",
        })
        self.assertEqual(response.status_code, 201)
        request = RegistrationRequest.objects.get(leader=self.leader)
        self.assertEqual(request.status, RegistrationRequest.Status.PENDING)
        self.assertEqual(request.invites.count(), 2)
        self.assertFalse(Team.objects.exists())
        self.assertFalse(Registration.objects.exists())
        self.assertContains(response, "does not reserve a seat", status_code=201)

    def test_team_size_limits_are_enforced(self):
        response = self.client.post(self.create_url(), {
            "team_name": "Too small", "member_emails": "",
        })
        self.assertEqual(response.status_code, 400)
        response = self.client.post(self.create_url(), {
            "team_name": "Too large", "member_emails": "a@example.test,b@example.test,c@example.test",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(RegistrationRequest.objects.exists())

    def test_signed_invite_requires_matching_verified_email(self):
        from participate.services.team_registration import create_team_request, invite_token, resolve_invite
        request = create_team_request(self.leader, self.round, "Potential", ["guest@example.test"]).request
        invite = request.invites.get()
        token = invite_token(invite)
        wrong = make_user("wrong@example.test", profile="internal", verified=True)
        with self.assertRaises(PermissionError):
            resolve_invite(token, wrong)
        unverified = make_user("guest@example.test", profile="internal")
        with self.assertRaises(PermissionError):
            resolve_invite(token, unverified)
        unverified.verified = True
        unverified.save(update_fields=["verified"])
        verified = unverified
        self.assertEqual(resolve_invite(token, verified).pk, invite.pk)

    def test_leader_can_cancel_pending_request_only_before_close(self):
        from participate.services.team_registration import create_team_request
        request = create_team_request(self.leader, self.round, "Potential", ["guest@example.test"]).request
        url = reverse("cancel_team_registration_request", kwargs={"request_id": request.pk})
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        request.refresh_from_db()
        self.assertEqual(request.status, RegistrationRequest.Status.CANCELLED)

    def test_another_user_cannot_cancel_request(self):
        from participate.services.team_registration import create_team_request
        request = create_team_request(self.leader, self.round, "Potential", ["guest@example.test"]).request
        other = make_user("p25-other@example.test", profile="internal")
        self.client.force_login(other)
        url = reverse("cancel_team_registration_request", kwargs={"request_id": request.pk})
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_leader_can_revoke_and_reissue_invite_and_old_token_stops_working(self):
        from participate.services.team_registration import (
            change_invite, create_team_request, invite_token, resolve_invite,
        )
        request = create_team_request(self.leader, self.round, "Potential", ["guest@example.test"]).request
        invite = request.invites.get()
        old_token = invite_token(invite)
        changed = change_invite(self.leader, request.pk, invite.pk, revoke=True)
        self.assertTrue(changed.allowed)
        changed = change_invite(self.leader, request.pk, invite.pk, revoke=False)
        self.assertTrue(changed.allowed)
        guest = make_user("guest@example.test", profile="internal", verified=True)
        with self.assertRaises(ValueError):
            resolve_invite(old_token, guest)
        invite.refresh_from_db()
        self.assertEqual(invite.status, RegistrationInvite.Status.INVITED)
