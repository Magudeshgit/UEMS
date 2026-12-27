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


class PhaseTenPublicExperienceTests(TestCase):

    def setUp(self):
        self.owner = make_user("p10-owner@example.test")
        self.published = make_event(self.owner, name="P10 Published Robotics", event_tags="Robotics")
        self.published.status = Event.STATUS_CHOICES[1][0]
        self.published.save(update_fields=["status"])
        self.draft = make_event(self.owner, name="P10 Draft Arts", event_tags="Arts")
        self.published_round = make_round(self.published, name="P10 Open Round")

    def test_home_is_public_shows_published_events_and_has_empty_state(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.published.event_name)
        self.assertNotContains(response, self.draft.event_name)
        Event.objects.filter(status="PUBLISHED").update(event_end=timezone.now() - timedelta(days=1))
        empty = self.client.get("/")
        self.assertEqual(empty.status_code, 200)
        self.assertContains(empty, "No upcoming events")

    def test_signed_in_home_goes_to_participant_dashboard(self):
        self.client.force_login(make_user("p10-home-user@example.test"))
        response = self.client.get("/")
        self.assertRedirects(response, reverse("participant_dashboard"))
