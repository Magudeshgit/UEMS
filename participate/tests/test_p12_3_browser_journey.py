from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import RegistrationMember
from provision.models import Event, RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class PhaseTwelveParticipantJourneyTests(TestCase):
    def test_discovery_card_opens_event_and_register_action_completes(self):
        owner = make_user("p12-journey-owner@example.test")
        event = make_event(owner, name="P12 Clickable Event", event_tags="Robotics")
        event.status = Event.STATUS_CHOICES[1][0]
        event.save(update_fields=["status"])
        round_obj = make_round(event, name="P12 Open Round")
        now = timezone.now()
        RegistrationConfiguration.objects.create(
            round=round_obj,
            registration_start=now - timedelta(hours=1),
            registration_end=now + timedelta(days=1),
            max_participants=10,
        )
        user = make_user("p12-journey-student@example.test", profile="internal")

        detail_url = reverse("event_detail", kwargs={"uuid": event.uuid, "event_name": event.event_name})
        discovery = self.client.get(reverse("event_discovery"))
        self.assertContains(discovery, f'href="{detail_url}"')
        self.client.force_login(user)
        detail = self.client.get(detail_url)
        register_url = reverse("registration_start", kwargs={"round_id": round_obj.pk})
        self.assertContains(detail, "Register for this round")
        self.assertContains(detail, f'href="{register_url}"')

        response = self.client.post(register_url, {"registration_type": "individual"})
        self.assertEqual(response.status_code, 201)
        self.assertTrue(RegistrationMember.objects.filter(round=round_obj, user=user).exists())
