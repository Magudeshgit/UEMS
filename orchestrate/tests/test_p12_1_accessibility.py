from django.test import TestCase
from django.urls import reverse

from identity.tests.factories import make_user
from participate.models import Registration
from provision.tests.factories import make_event, make_round


class PhaseTwelveOrganizerEditLinkTests(TestCase):
    def test_registered_track_and_round_have_no_unusable_edit_links(self):
        owner = make_user("p12-a11y-owner@example.test")
        event = make_event(owner, name="P12 Read Only Links")
        round_obj = make_round(event)
        Registration.objects.create(round=round_obj, registrar=make_user("p12-a11y-member@example.test"))
        self.client.force_login(owner)

        response = self.client.get(reverse(
            "event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name},
        ))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, reverse("edit_track", kwargs={"uuid": event.uuid, "track_id": round_obj.track_id}))
        self.assertNotContains(response, reverse("edit_round", kwargs={"uuid": event.uuid, "round_id": round_obj.pk}))
        self.assertContains(response, "Read only while registrations exist")
