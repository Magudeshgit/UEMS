from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from audit.models import AuditEntry
from audit.services import record
from identity.access_services import record_access_change
from identity.tests.factories import make_user
from orchestrate.services.configuration import delete_configuration
from provision.models import AttendanceConfiguration
from provision.tests.factories import make_event, make_round


class PhaseSixAuditTests(TestCase):
    def setUp(self):
        self.owner = make_user("p6-audit-owner@example.test")
        self.delegate = make_user("p6-audit-delegate@example.test")
        self.event = make_event(self.owner, name="Audit Event")
        self.round = make_round(self.event)

    def test_record_writes_one_entry_and_drops_sensitive_data(self):
        record(self.owner, "test.action", self.round, data={"round_id": self.round.pk, "token": "private", "password": "private"})
        self.assertEqual(AuditEntry.objects.count(), 1)
        entry = AuditEntry.objects.get()
        self.assertEqual(entry.event, self.event)
        self.assertEqual(entry.object_type, "provision.eventround")
        self.assertEqual(entry.data, {"round_id": self.round.pk})

    def test_audit_view_is_creator_only_and_read_only(self):
        record(self.owner, "test.action", self.round)
        url = reverse("event_audit", kwargs={"uuid": self.event.uuid, "event_name": self.event.event_name})
        self.client.force_login(self.delegate)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url).status_code, 405)
        self.client.force_login(self.owner)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["entries"]), 1)

    def test_configuration_delete_records_exactly_one_entry(self):
        now = timezone.now()
        config = AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Door", attendance_window_start=now,
            attendance_window_close=now + timedelta(hours=1), creator=self.owner,
        )
        delete_configuration(self.owner, config, action="attendance_config.delete")
        self.assertEqual(AuditEntry.objects.filter(action="attendance_config.delete").count(), 1)
        self.assertFalse(AttendanceConfiguration.objects.filter(pk=config.pk).exists())

    def test_access_change_records_one_entry(self):
        record_access_change(self.owner, self.event, self.delegate, "access.update", grant_count=2)
        entry = AuditEntry.objects.get(action="access.update")
        self.assertEqual(entry.actor, self.owner)
        self.assertEqual(entry.event, self.event)
        self.assertEqual(entry.data["delegate_id"], self.delegate.pk)

    def test_invalid_actor_or_missing_event_fails_closed(self):
        with self.assertRaises(ValidationError):
            record(self.delegate, "test.action", self.owner)
