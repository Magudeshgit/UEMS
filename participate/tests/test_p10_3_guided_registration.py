from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import (
    AttendanceLog, Registration, RegistrationInvite, RegistrationMember, RegistrationRequest,
    RoundFileSubmission,
)
from provision.models import (
    AttendanceConfiguration, Event, FileSubmissionConfiguration, FileSubmissionManager,
    RegistrationConfiguration, TeamConfiguration,
)
from orchestrate.models import ProgressionState
from provision.tests.factories import make_event, make_round


class PhaseTenGuidedRegistrationTests(TestCase):

    def setUp(self):
        self.owner = make_user("p10-guide-owner@example.test")
        self.event = make_event(self.owner, name="P10 Guided Registration")
        self.event.status = "PUBLISHED"
        self.event.save(update_fields=["status"])
        self.round = make_round(self.event, name="Guided Round")
        self.user = make_user("p10-guide-user@example.test", profile="internal")
        now = timezone.now()
        self.config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=now - timedelta(hours=1),
            registration_end=now + timedelta(days=1), max_participants=10,
        )
        self.client.force_login(self.user)

    def test_individual_registration_has_confirmation_and_dashboard_next_step(self):
        url = reverse("registration_start", kwargs={"round_id": self.round.pk})
        response = self.client.post(url, {"registration_type": "individual"})
        self.assertEqual(response.status_code, 201)
        self.assertContains(response, "Registration confirmed", status_code=201)
        self.assertTrue(RegistrationMember.objects.filter(round=self.round, user=self.user).exists())

    def test_team_validation_keeps_typed_values_on_screen(self):
        team = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Guided Teams", min_team_size=2,
            max_team_size=4, creator=self.owner,
        )
        self.config.team_configuration = team
        self.config.save(update_fields=["team_configuration"])
        response = self.client.post(reverse("registration_start", kwargs={"round_id": self.round.pk}), {
            "registration_type": "team", "team_name": "Blue Comets", "member_emails": "invalid-email",
        })
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Blue Comets", status_code=400)
        self.assertContains(response, "invalid-email", status_code=400)
        self.assertContains(response, "valid email address", status_code=400)
        self.assertFalse(RegistrationRequest.objects.exists())

    def test_valid_team_request_shows_next_step_and_creates_only_pending_request(self):
        team = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Guided Teams", min_team_size=2,
            max_team_size=4, creator=self.owner,
        )
        self.config.team_configuration = team
        self.config.save(update_fields=["team_configuration"])
        response = self.client.post(reverse("registration_start", kwargs={"round_id": self.round.pk}), {
            "registration_type": "team", "team_name": "Blue Comets", "member_emails": "member@example.test",
        })
        self.assertEqual(response.status_code, 201)
        self.assertContains(response, "Track team request", status_code=201)
        self.assertEqual(RegistrationRequest.objects.get().status, RegistrationRequest.Status.PENDING)
        self.assertFalse(Registration.objects.exists())

    def test_team_request_entry_route_redirects_into_guided_steps(self):
        team = TeamConfiguration.objects.create(
            event=self.event, team_configuration_name="Guided Teams", min_team_size=2,
            max_team_size=4, creator=self.owner,
        )
        self.config.team_configuration = team
        self.config.save(update_fields=["team_configuration"])
        response = self.client.get(reverse("create_team_registration_request", kwargs={"round_id": self.round.pk}))
        self.assertRedirects(
            response, reverse("registration_start", kwargs={"round_id": self.round.pk}),
            fetch_redirect_response=False,
        )
