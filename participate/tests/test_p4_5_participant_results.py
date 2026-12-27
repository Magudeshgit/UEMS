from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from orchestrate.models import ProgressionState
from participate.models import Registration, RegistrationMember
from participate.services.registration import eligibility
from provision.models import RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class ParticipantResultTests(TestCase):
    def setUp(self):
        self.owner = make_user("p45-owner@example.test")
        self.user = make_user("p45-user@example.test", profile="internal")
        self.event = make_event(self.owner, name="P4.5 Results")
        self.previous = make_round(self.event)
        self.next_round = make_round(
            self.event, name="Next Round", round_generic="PROGRESSIVE", previous_round=self.previous,
        )
        self.registration = Registration.objects.create(round=self.previous, registrar=self.user)
        RegistrationMember.objects.create(registration=self.registration, round=self.previous, user=self.user)
        self.state = ProgressionState.objects.create(
            registration=self.registration, round=self.previous, status="QUALIFIED", attested_member=self.user,
        )
        RegistrationConfiguration.objects.create(
            round=self.next_round, registration_start=timezone.now() - timedelta(minutes=1),
            registration_end=timezone.now() + timedelta(days=1), allow_internal_registration=True,
        )

    def test_progressive_round_requires_published_qualified_previous_result(self):
        result = eligibility(self.user, self.next_round)
        self.assertFalse(result.allowed)
        self.assertIn("not been published", result.reason)
        self.previous.results_published_at = timezone.now()
        self.previous.save(update_fields=["results_published_at"])
        self.assertTrue(eligibility(self.user, self.next_round).allowed)
        self.state.status = "ELIMINATED"
        self.state.save(update_fields=["status"])
        self.assertFalse(eligibility(self.user, self.next_round).allowed)

    def test_dashboard_shows_published_status_without_scores(self):
        self.client.force_login(self.user)
        url = reverse("participant_dashboard")
        self.assertNotContains(self.client.get(url), "Qualified")
        self.previous.results_published_at = timezone.now()
        self.previous.save(update_fields=["results_published_at"])
        response = self.client.get(url)
        self.assertContains(response, "Qualified")
        self.assertNotContains(response, "91.25")

