from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from audit.models import AuditEntry
from identity.tests.factories import make_user
from participate.models import Registration, RegistrationMember, RegistrationRequest
from participate.services.registration import cancel_registration
from participate.services.team_registration import create_team_request
from participate.tasks import expire_registration_requests
from provision.models import RegistrationConfiguration, TeamConfiguration
from provision.tests.factories import make_event, make_round
from unittest.mock import patch


class PhaseSixRegistrationAuditTests(TestCase):
    def test_registration_cancellation_writes_exactly_one_event_audit_entry(self):
        owner = make_user("p6-reg-audit-owner@example.test")
        member = make_user("p6-reg-audit-member@example.test")
        event = make_event(owner, name="Registration audit")
        round_obj = make_round(event)
        RegistrationConfiguration.objects.create(
            round=round_obj, registration_start=timezone.now() - timedelta(hours=1),
            registration_end=timezone.now() + timedelta(hours=1),
        )
        registration = Registration.objects.create(round=round_obj, registrar=member)
        RegistrationMember.objects.create(registration=registration, round=round_obj, user=member)
        result = cancel_registration(member, registration)
        self.assertTrue(result.allowed)
        entries = AuditEntry.objects.filter(action="registration.cancel")
        self.assertEqual(entries.count(), 1)
        self.assertEqual(entries.get().event, event)

    def test_scheduled_team_request_expiry_is_audited_as_system_action(self):
        owner = make_user("p6-expiry-audit-owner@example.test")
        leader = make_user("p6-expiry-audit-leader@example.test", profile="internal", verified=True)
        event = make_event(owner, name="Scheduled expiry audit")
        round_obj = make_round(event)
        RegistrationConfiguration.objects.create(
            round=round_obj, registration_start=timezone.now() - timedelta(days=2),
            registration_end=timezone.now() - timedelta(hours=1),
        )
        RegistrationRequest.objects.create(round=round_obj, leader=leader, team_name="Expired team")
        with patch("participate.tasks.notify"):
            self.assertEqual(expire_registration_requests(), 1)
        entry = AuditEntry.objects.get(action="registration_request.expire")
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.event, event)
        self.assertEqual(entry.data, {"reason": "scheduled_registration_close"})

    def test_team_request_creation_writes_one_audit_entry(self):
        owner = make_user("p6-team-audit-owner@example.test")
        leader = make_user("p6-team-audit-leader@example.test", profile="internal", verified=True)
        event = make_event(owner, name="Team request audit")
        round_obj = make_round(event)
        team_config = TeamConfiguration.objects.create(
            event=event, team_configuration_name="Teams", min_team_size=2,
            max_team_size=3, creator=owner,
        )
        RegistrationConfiguration.objects.create(
            round=round_obj, registration_start=timezone.now() - timedelta(hours=1),
            registration_end=timezone.now() + timedelta(hours=1), team_configuration=team_config,
        )
        result = create_team_request(leader, round_obj, "Audit team", ["p6-team-audit-member@example.test"])
        self.assertTrue(result.allowed)
        entries = AuditEntry.objects.filter(action="registration_request.create")
        self.assertEqual(entries.count(), 1)
        self.assertEqual(entries.get().event, event)
        self.assertEqual(entries.get().data, {"invite_count": 1})
