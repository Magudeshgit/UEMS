from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from provision.models import Event, RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class PublicEventDiscoveryTests(TestCase):
    def setUp(self):
        now = timezone.now()
        creator = make_user("p22-creator@example.test")
        self.published = make_event(creator, name="Published robotics", event_start=now + timedelta(days=5),
                                    event_end=now + timedelta(days=6), event_tags="robotics, engineering")
        self.published.status = "PUBLISHED"
        self.published.save(update_fields=["status"])
        self.round = make_round(self.published, round_start=now + timedelta(days=5),
                                round_end=now + timedelta(days=6))
        self.draft = make_event(creator, name="Draft robotics", event_start=now + timedelta(days=8),
                                event_end=now + timedelta(days=9), event_tags="robotics")

    def test_discovery_excludes_drafts_and_filters_by_tag_and_date(self):
        response = self.client.get(reverse("event_discovery"), {"tag": "robotics", "date_from": "2026-01-01"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.published.event_name)
        self.assertNotContains(response, self.draft.event_name)
        filtered = self.client.get(reverse("event_discovery"), {"tag": "unmatched"})
        self.assertNotContains(filtered, self.published.event_name)

    def test_draft_event_detail_is_404_and_published_detail_has_round_and_reason(self):
        self.assertEqual(self.client.get(reverse("event_detail", kwargs={
            "uuid": self.draft.uuid, "event_name": self.draft.event_name,
        })).status_code, 404)
        response = self.client.get(reverse("event_detail", kwargs={
            "uuid": self.published.uuid, "event_name": self.published.event_name,
        }))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.round.round_name)
        self.assertContains(response, "Registration is not set up for this round.")

    def test_unavailable_registration_reason_is_shown(self):
        config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() + timedelta(days=2),
            registration_end=timezone.now() + timedelta(days=3), max_participants=10,
        )
        response = self.client.get(reverse("event_detail", kwargs={
            "uuid": self.published.uuid, "event_name": self.published.event_name,
        }))
        self.assertContains(response, "Registration opens")
