from django.contrib.auth.models import Group
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from identity.tests.factories import make_user
from participate.models import Registration
from provision.tests.factories import make_event, make_round


class PhaseSixOrganizerDashboardTests(TestCase):
    def test_event_dashboard_query_count_does_not_grow_with_rounds(self):
        owner = make_user("p6-event-dash-owner@example.test")
        event = make_event(owner, name="Round Dashboard")
        rounds = [make_round(event, name="First")]
        Registration.objects.create(round=rounds[0], registrar=make_user("p6-event-dash-member@example.test"))
        self.client.force_login(owner)
        url = reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name})
        with CaptureQueriesContext(connection) as before:
            first = self.client.get(url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.context["registrations_count"], 1)
        rounds.extend(make_round(event, name=f"Round {index}") for index in range(2, 8))
        with CaptureQueriesContext(connection) as after:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(before), len(after))
        self.assertEqual(len(response.context["dashboard_rounds"]), 8)

    def test_organizer_dashboard_uses_real_event_and_registration_figures(self):
        owner = make_user("p6-org-dash-owner@example.test")
        owner.groups.add(Group.objects.get_or_create(name="organizer")[0])
        event = make_event(owner, name="Real organizer figures")
        round_obj = make_round(event)
        Registration.objects.create(round=round_obj, registrar=make_user("p6-org-dash-member@example.test"))
        self.client.force_login(owner)
        response = self.client.get(reverse("orchestrate_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_events"], 1)
        self.assertEqual(response.context["total_registrations"], 1)

    def test_organizer_dashboard_query_count_does_not_grow_with_events(self):
        owner = make_user("p6-org-query-owner@example.test")
        owner.groups.add(Group.objects.get_or_create(name="organizer")[0])
        event = make_event(owner, name="Organizer query baseline")
        round_obj = make_round(event)
        Registration.objects.create(round=round_obj, registrar=make_user("p6-org-query-member0@example.test"))
        self.client.force_login(owner)
        url = reverse("orchestrate_dashboard")
        with CaptureQueriesContext(connection) as before:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        for index in range(1, 7):
            event = make_event(owner, name=f"Organizer query event {index}")
            round_obj = make_round(event)
            Registration.objects.create(
                round=round_obj, registrar=make_user(f"p6-org-query-member{index}@example.test"),
            )
        with CaptureQueriesContext(connection) as after:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(before), len(after))
        self.assertEqual(response.context["total_events"], 7)
        self.assertEqual(response.context["total_registrations"], 7)
