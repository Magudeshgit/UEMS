from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationRequest
from participate.services.team_registration import invite_token
from provision.models import RegistrationConfiguration, TeamConfiguration
from provision.tests.factories import make_event, make_round


class OrganizerRegistrationListTests(TestCase):
    def setUp(self):
        self.owner = make_user("p29-owner@example.test")
        self.event = make_event(self.owner, name="P29 Event")
        self.round = make_round(self.event)
        self.config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(hours=1),
            registration_end=timezone.now() + timedelta(hours=1), max_participants=20,
        )

    def url(self):
        return reverse("organizer_registration_list", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk,
        })

    def test_pending_requests_are_separate_and_excluded_from_confirmed_count(self):
        participant = make_user("p29-participant@example.test", profile="internal")
        Registration.objects.create(round=self.round, registrar=participant)
        RegistrationRequest.objects.create(round=self.round, leader=make_user("p29-leader@example.test"), team_name="Waiting Team")
        self.client.force_login(self.owner)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["registration_count"], 1)
        self.assertEqual(len(response.context["pending_requests"]), 1)
        self.assertContains(response, "Waiting Team")
        self.assertContains(response, "Confirmed registrations (1)")

    def test_no_registration_read_permission_returns_403(self):
        stranger = make_user("p29-stranger@example.test")
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(self.url()).status_code, 403)

    def test_publish_individual_and_team_registration_organizer_journey(self):
        self.client.force_login(self.owner)
        publish = reverse("publish_event", kwargs={"uuid": self.event.uuid, "event_name": self.event.event_name})
        self.assertEqual(self.client.post(publish).status_code, 302)
        team_config = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Teams", min_team_size=2,
            max_team_size=2, creator=self.owner,
        )
        self.config.team_configuration = team_config
        self.config.save(update_fields=["team_configuration"])

        individual = make_user("p29-individual@example.test", profile="internal", verified=True)
        self.client.force_login(individual)
        self.assertEqual(self.client.post(reverse("register_individual", kwargs={"round_id": self.round.pk})).status_code, 201)

        leader = make_user("p29-team-leader@example.test", profile="internal", verified=True)
        self.client.force_login(leader)
        response = self.client.post(reverse("create_team_registration_request", kwargs={"round_id": self.round.pk}), {
            "team_name": "Waiting Team", "member_emails": "p29-team-member@example.test",
        })
        self.assertEqual(response.status_code, 201)
        pending = RegistrationRequest.objects.get(leader=leader)
        self.client.force_login(self.owner)
        response = self.client.get(self.url())
        self.assertEqual(response.context["registration_count"], 1)
        self.assertEqual(len(response.context["pending_requests"]), 1)

        member = make_user("p29-team-member@example.test", profile="internal", verified=True)
        self.client.force_login(member)
        invite = pending.invites.get()
        response = self.client.post(reverse("respond_registration_invite", kwargs={"token": invite_token(invite)}), {
            "action": "accept",
        })
        self.assertEqual(response.status_code, 201)
        self.client.force_login(self.owner)
        response = self.client.get(self.url())
        self.assertEqual(response.context["registration_count"], 2)
        self.assertEqual(len(response.context["pending_requests"]), 0)
