from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.test import Client, TestCase
from django.utils import timezone

from identity.models import AccessControl, AccessControlMap
from identity.tests.factories import make_user
from participate.models import Registration
from provision.models import AttendanceConfiguration, EventRound, SupportFile, File
from provision.tests.factories import make_event, make_round


class KnownBugRegressionTests(TestCase):
    def setUp(self):
        self.owner = make_user("p12-owner@example.test")
        self.event = make_event(self.owner, name="P12 Event")
        self.round = make_round(self.event)

    def test_broken_model_strings_are_safe(self):
        registration = Registration(round=self.round, registrar=self.owner)
        self.assertIn(self.owner.get_full_name(), str(registration))
        self.assertIn("Check In", str(AttendanceConfiguration(
            round=self.round, configuration_name="Check In",
            attendance_window_start=timezone.now(),
            attendance_window_close=timezone.localdate() + timedelta(days=1),
        )))
        acl_map = AccessControlMap.objects.create(name="Scope", creator=self.owner)
        self.assertEqual(str(acl_map), "Scope")
        file = File.objects.create(original_name="Brief.pdf", generated_name="brief.pdf", file_size=2, creator=self.owner)
        self.assertIn("Brief.pdf", str(SupportFile(user=self.owner, purpose="Brief", file=file)))

    def test_evaluation_template_list_uses_jury_panel_access(self):
        delegate = make_user("p12-delegate@example.test")
        AccessControl.objects.create(
            user=delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(self.event),
            object_id=self.event.pk, code_name="read_event_config",
        )
        client = Client()
        client.force_login(delegate)
        response = client.get(f"/orchestrate/evaluation-templates/{self.event.uuid}/{self.event.event_name}/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "P12 Template")
        self.assertNotIn("{{", response.content.decode())
        self.assertNotIn("{%", response.content.decode())
