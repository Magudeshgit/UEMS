from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from provision.forms import EventForm, EventRoundForm, TeamConfigurationForm, RegistrationConfigurationForm
from provision.tests.factories import make_event, make_round


class LifecycleFormTests(TestCase):
    def setUp(self):
        self.event = make_event(name="Form Event")
        self.round = make_round(self.event)

    def test_event_date_order_is_validated(self):
        now = timezone.now()
        payload = {
            "event_name": "Bad Dates", "event_short_description": "", "event_long_description": "",
            "event_tags": "", "event_start": now + timedelta(days=3),
            "event_end": now + timedelta(days=2), "event_venue": "Hall",
            "event_generic": "EXECUTION", "organizer_name": "Team",
        }
        self.assertFalse(EventForm(payload).is_valid())

    def test_round_must_fit_inside_event(self):
        payload = {
            "round_name": "Outside", "round_description": "", "round_generic": "PUBLIC",
            "round_mode": "OFFLINE", "round_start": self.event.event_end + timedelta(hours=1),
            "round_end": self.event.event_end + timedelta(days=1), "round_venue": "Hall",
            "compulsory_participation": True,
        }
        self.assertFalse(EventRoundForm(payload, event=self.event).is_valid())

    def test_team_size_bounds_and_positive_registration_capacity(self):
        self.assertFalse(TeamConfigurationForm({
            "team_configuration_name": "Bad", "min_team_size": 4, "max_team_size": 2,
        }).is_valid())
        self.assertFalse(RegistrationConfigurationForm({
            "registration_start": timezone.now(), "registration_end": timezone.now() + timedelta(days=1),
            "max_participants": 0,
        }, round=self.round).is_valid())

    def test_valid_team_size_is_accepted(self):
        self.assertTrue(TeamConfigurationForm({
            "team_configuration_name": "Good", "min_team_size": 2, "max_team_size": 5,
        }).is_valid())
