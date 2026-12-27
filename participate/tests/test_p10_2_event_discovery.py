from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import (
    AttendanceLog, Registration, RegistrationInvite, RegistrationMember, RegistrationRequest,
    RoundFileSubmission,
)
from provision.models import (
    AttendanceConfiguration, Event, File, FileSubmissionConfiguration, FileSubmissionManager,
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

    def test_discovery_uses_category_local_poster_and_filter(self):
        response = self.client.get(reverse("event_discovery"), {"tag": "robotics"})
        self.assertEqual(response.status_code, 200)
        item = response.context["events"][0]
        self.assertEqual(item.poster_url, "/static/images/demo-posters/robotics.svg")
        self.assertContains(response, self.published.event_name)
        self.assertNotContains(response, self.draft.event_name)

    def test_public_uploaded_poster_is_used_and_private_poster_falls_back_locally(self):
        public_file = File.objects.create(
            original_name="robotics.jpg", generated_name="p10-public-robotics.jpg", file_size=200,
            public_viewable=True, presence_verified=True, creator=self.owner,
        )
        self.published.poster = public_file
        self.published.save(update_fields=["poster"])
        with patch.dict("os.environ", {"ENDPOINT_URL": "https://files.example.test"}):
            public_response = self.client.get(reverse("event_discovery"))
        public_item = next(item for item in public_response.context["events"] if item.pk == self.published.pk)
        self.assertEqual(public_item.poster_url, "https://files.example.test/p10-public-robotics.jpg")
        public_file.public_viewable = False
        public_file.save(update_fields=["public_viewable"])
        private_response = self.client.get(reverse("event_discovery"))
        private_item = next(item for item in private_response.context["events"] if item.pk == self.published.pk)
        self.assertEqual(private_item.poster_url, "/static/images/demo-posters/robotics.svg")

    def test_event_page_shows_round_timeline_and_guided_register_action(self):
        now = timezone.now()
        RegistrationConfiguration.objects.create(
            round=self.published_round, registration_start=now - timedelta(hours=1),
            registration_end=now + timedelta(days=1), max_participants=10,
        )
        self.client.force_login(make_user("p10-detail-user@example.test", profile="internal"))
        response = self.client.get(reverse("event_detail", kwargs={
            "uuid": self.published.uuid, "event_name": self.published.event_name,
        }))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.published_round.round_name)
        self.assertContains(response, reverse("registration_start", kwargs={"round_id": self.published_round.pk}))
        self.assertEqual(response.context["rounds"][0]["timeline_state"], "upcoming")

    def test_anonymous_event_page_links_to_guided_registration_with_sign_in_reason(self):
        now = timezone.now()
        RegistrationConfiguration.objects.create(
            round=self.published_round, registration_start=now - timedelta(hours=1),
            registration_end=now + timedelta(days=1), max_participants=10,
        )
        response = self.client.get(reverse("event_detail", kwargs={
            "uuid": self.published.uuid, "event_name": self.published.event_name,
        }))
        self.assertContains(response, "Sign in to register")
        self.assertContains(response, reverse("registration_start", kwargs={"round_id": self.published_round.pk}))
        self.assertContains(response, "Sign in to check your registration eligibility.")

    def test_all_registration_availability_reasons_render(self):
        user = make_user("p10-ineligible@example.test", profile="external")
        self.client.force_login(user)
        rounds = [make_round(self.published, name=f"P10 Availability {index}") for index in range(4)]
        now = timezone.now()
        RegistrationConfiguration.objects.create(
            round=rounds[0], registration_start=now + timedelta(days=2),
            registration_end=now + timedelta(days=3), max_participants=10,
        )
        RegistrationConfiguration.objects.create(
            round=rounds[1], registration_start=now - timedelta(days=3),
            registration_end=now - timedelta(days=2), max_participants=10,
        )
        RegistrationConfiguration.objects.create(
            round=rounds[2], registration_start=now - timedelta(hours=1),
            registration_end=now + timedelta(days=1), max_participants=1,
        )
        Registration.objects.create(round=rounds[2], registrar=make_user("p10-full@example.test"))
        RegistrationConfiguration.objects.create(
            round=rounds[3], registration_start=now - timedelta(hours=1),
            registration_end=now + timedelta(days=1), max_participants=10,
        )
        response = self.client.get(reverse("event_detail", kwargs={
            "uuid": self.published.uuid, "event_name": self.published.event_name,
        }))
        messages = [item["registration_message"] for item in response.context["rounds"]]
        self.assertTrue(any("Registration opens" in value for value in messages))
        self.assertIn("Registration is closed for this round.", messages)
        self.assertIn("Registration is full.", messages)
        self.assertIn("Registration is not open to your account type.", messages)
