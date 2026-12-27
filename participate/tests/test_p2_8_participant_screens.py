from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import MemberMap, Registration, RegistrationInvite, RegistrationMember, RegistrationRequest, Team
from provision.models import RegistrationConfiguration, TeamConfiguration
from provision.tests.factories import make_event, make_round


class ParticipantScreensTests(TestCase):
    def setUp(self):
        self.owner = make_user("p28-owner@example.test")
        self.event = make_event(self.owner, name="P28 Own Event")
        self.event.status = "PUBLISHED"
        self.event.save(update_fields=["status"])
        self.round = make_round(self.event)
        self.team_config = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Teams", min_team_size=2, max_team_size=3,
            creator=self.owner,
        )
        self.config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(hours=1),
            registration_end=timezone.now() + timedelta(hours=1), max_participants=10,
            team_configuration=self.team_config,
        )
        self.user = make_user("p28-user@example.test", profile="internal", verified=True)
        self.other = make_user("p28-other@example.test", profile="internal", verified=True)

    def test_dashboard_shows_only_own_registration_request_and_invite(self):
        RegistrationRequest.objects.create(round=self.round, leader=self.user, team_name="My Pending Team")
        RegistrationRequest.objects.create(round=self.round, leader=self.other, team_name="Other Pending Team")
        invited_request = RegistrationRequest.objects.create(
            round=self.round, leader=self.other, team_name="Invitation Team",
        )
        RegistrationInvite.objects.create(request=invited_request, email=self.user.email)
        client = self.client
        client.force_login(self.user)
        response = client.get(reverse("participant_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My Pending Team")
        self.assertNotContains(response, "Other Pending Team")
        self.assertContains(response, "Invitation Team")
        self.assertContains(response, "Pending")
        self.assertContains(response, "invitation")

    def test_individual_can_cancel_before_close_and_seat_is_freed(self):
        registration = Registration.objects.create(round=self.round, registrar=self.user)
        RegistrationMember.objects.create(registration=registration, round=self.round, user=self.user)
        self.client.force_login(self.user)
        url = reverse("cancel_participant_registration", kwargs={"registration_id": registration.pk})
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Registration.objects.filter(pk=registration.pk).exists())

    def test_non_leader_cannot_cancel_team_registration(self):
        team = Team.objects.create(team_name="Shared Team", team_lead=self.user, creator=self.user)
        leader_map = MemberMap.objects.create(role_name="Leader", member=self.user, consented=True)
        member_map = MemberMap.objects.create(role_name="Member", member=self.other, consented=True)
        team.member_map.add(leader_map, member_map)
        registration = Registration.objects.create(round=self.round, registrar=self.user, team=team)
        RegistrationMember.objects.create(registration=registration, round=self.round, user=self.user)
        RegistrationMember.objects.create(registration=registration, round=self.round, user=self.other)
        self.client.force_login(self.other)
        url = reverse("cancel_participant_registration", kwargs={"registration_id": registration.pk})
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Registration.objects.filter(pk=registration.pk).exists())
