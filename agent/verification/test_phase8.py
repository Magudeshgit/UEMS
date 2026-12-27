"""Phase 8 acceptance tests. Owner-controlled: agents must not edit."""
import re
from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from identity.tests.factories import make_user
from provision.tests.factories import make_event
from provision.models import RegistrationConfiguration, TeamConfiguration
from participate.models import Registration


class P82Teams(TestCase):
    def setUp(self):
        owner = make_user("owner@example.test")
        self.event = make_event(owner, status="PUBLISHED")
        self.config = RegistrationConfiguration.objects.get(round__track__event=self.event)
        now = timezone.now()
        self.config.registration_start = now - timedelta(days=1)
        self.config.registration_end = now + timedelta(days=1)
        self.config.save()
        self.client.force_login(make_user("student@example.test", profile="internal"))

    def make_team_round(self):
        self.config.team_configuration = TeamConfiguration.objects.create(event=self.event,
            team_configuration_name="Duo", min_team_size=2, max_team_size=4, creator=self.event.creator)
        self.config.save()

    def register(self):
        return self.client.post(reverse("register_individual", args=[self.config.round_id]))

    def page(self):
        return self.client.get(reverse("event_detail", args=[self.event.uuid, self.event.event_name])).content.decode()

    def test_solo_round_still_registers(self):
        self.register()
        self.assertEqual(Registration.objects.count(), 1)

    def test_team_round_refuses_solo(self):
        self.make_team_round()
        self.assertGreaterEqual(self.register().status_code, 400)
        self.assertEqual(Registration.objects.count(), 0)

    def test_team_form_on_event_page(self):
        self.make_team_round()
        html = self.page()
        self.assertIn(reverse("create_team_registration_request", args=[self.config.round_id]), html)
        self.assertNotIn(reverse("register_individual", args=[self.config.round_id]), html)


class P85Navigation(TestCase):
    def setUp(self):
        self.client.force_login(make_user("student@example.test", profile="internal"))

    def test_no_dead_links(self):
        for name in ("participant_dashboard", "event_discovery"):
            html = self.client.get(reverse(name)).content.decode()
            self.assertEqual(re.findall(r'<a\s[^>]*href="#?"', html), [], name)

    def test_support_library_is_a_page(self):
        self.client.force_login(make_user("org@example.test"))
        response = self.client.get(reverse("support_library"))
        if response.status_code == 200:
            self.assertIn("text/html", response["Content-Type"])
        else:
            self.assertIn(response.status_code, (302, 403))
