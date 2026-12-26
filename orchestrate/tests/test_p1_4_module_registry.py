from django.test import TestCase
from django.urls import reverse

from identity.tests.factories import make_user
from provision.modules import MODULES, round_modules, sidebar_modules
from provision.tests.factories import make_event, make_round


class ModuleRegistryTests(TestCase):
    def test_event_dashboard_renders_registry_sidebar_and_empty_round_coverage(self):
        owner = make_user("p14-owner@example.test")
        event = make_event(owner, name="Registry Event")
        round_obj = make_round(event)
        self.client.force_login(owner)
        response = self.client.get(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        for module in sidebar_modules():
            with self.subTest(module=module["key"]):
                self.assertIn(module["label"], html)
        coverage = response.context["round_module_coverage"][round_obj.pk]
        self.assertEqual({item["key"] for item in coverage}, {item["key"] for item in round_modules()})
        self.assertTrue(all(not item["configured"] for item in coverage))
        # Rendered HTML must actually display the coverage badges, not an empty strip.
        self.assertIn("Registration: Off", html)
        self.assertIn("Jury Panel: Off", html)
        self.assertIn("File Submission: Off", html)
        # Registry sidebar must also appear on module pages (not only event_dashboard).
        for route in ("registration_configuration", "jury_panel_list", "file_submission_list", "team_configuration_list", "evaluation_template_list"):
            with self.subTest(sidebar_route=route):
                sub_html = self.client.get(reverse(route, kwargs={"uuid": event.uuid, "event_name": event.event_name})).content.decode()
                for module in sidebar_modules():
                    self.assertIn(module["label"], sub_html)

    def test_registry_has_explicit_contract_fields(self):
        self.assertTrue(MODULES)
        for module in MODULES:
            self.assertEqual(set(module), {"key", "label", "scope", "model", "url_name", "permission_suffix"})
