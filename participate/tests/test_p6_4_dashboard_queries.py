from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationMember
from provision.tests.factories import make_event, make_round


class PhaseSixParticipantDashboardTests(TestCase):
    def test_query_count_does_not_grow_with_registration_count_and_counts_match(self):
        owner = make_user("p6-dash-owner@example.test")
        user = make_user("p6-dash-user@example.test")
        event = make_event(owner, name="Dashboard counts")
        rounds = [make_round(event, name=f"Round {index}") for index in range(6)]
        for round_obj in rounds[:1]:
            registration = Registration.objects.create(round=round_obj, registrar=user)
            RegistrationMember.objects.create(registration=registration, round=round_obj, user=user)
        self.client.force_login(user)
        url = reverse("participant_dashboard")
        with CaptureQueriesContext(connection) as before:
            first = self.client.get(url)
        for round_obj in rounds[1:]:
            registration = Registration.objects.create(round=round_obj, registrar=user)
            RegistrationMember.objects.create(registration=registration, round=round_obj, user=user)
        with CaptureQueriesContext(connection) as after:
            response = self.client.get(url)
        self.assertEqual(len(before), len(after))
        self.assertEqual(response.context["dashboard_counts"]["registrations"], 6)
        self.assertEqual(first.context["dashboard_counts"]["registrations"], 1)

    def test_achievements_link_is_hidden_while_award_rule_is_undecided(self):
        user = make_user("p6-hidden-achievement@example.test")
        self.client.force_login(user)
        response = self.client.get(reverse("participant_dashboard"))
        self.assertNotContains(response, "Achievements")
        self.assertNotContains(response, "Points")
        self.assertNotContains(response, "Rank")
