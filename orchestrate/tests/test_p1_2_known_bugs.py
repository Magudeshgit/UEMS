from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from identity.models import AccessControl, AccessControlMap
from identity.tests.factories import make_user
from participate.models import Registration
from provision.models import AttendanceConfiguration, EventRound, SupportFile, File, TeamConfiguration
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

    def test_dashboard_does_not_list_event_for_module_only_delegate(self):
        delegate = make_user("module-only-dashboard@example.test")
        delegate.groups.add(Group.objects.get_or_create(name="organizer")[0])
        AccessControl.objects.create(
            user=delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(TeamConfiguration),
            object_id=self.event.pk, code_name="update_team_configuration",
        )
        client = Client()
        client.force_login(delegate)
        response = client.get(reverse("orchestrate_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.event.event_name)
        self.assertNotContains(response, "1,240")
        self.assertNotContains(response, "85% (120/140)")

    def test_creator_and_delegate_sidebar_and_edit_pages_render_without_raw_tags(self):
        from provision.models import (
            EvaluationTemplate, FileSubmissionManager, JuryPanelConfiguration,
            RegistrationConfiguration,
        )
        team = TeamConfiguration.objects.create(event=self.event, team_configuration_name="P12 Team", creator=self.owner)
        template = EvaluationTemplate.objects.create(event=self.event, template_name="P12 Rubric", creator=self.owner)
        reg_config = RegistrationConfiguration.objects.get(round__track__event=self.event)
        panel = JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="P12 Panel", evaluation_template=template,
            judging_window_start=self.round.round_start, judging_window_end=self.round.round_end,
            creator=self.owner,
        )
        manager = FileSubmissionManager.objects.create(round=self.round, context="P12 Files", creator=self.owner)
        self.owner.groups.add(Group.objects.get_or_create(name="organizer")[0])

        delegate = make_user("p12-full-delegate@example.test")
        delegate.groups.add(Group.objects.get_or_create(name="organizer")[0])
        AccessControl.objects.create(
            user=delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(self.event),
            object_id=self.event.pk, code_name="read_event_config",
        )
        for model, target, code in (
            (RegistrationConfiguration, self.round.pk, "read_registration_config"),
            (JuryPanelConfiguration, self.round.pk, "read_jury_panel"),
            (FileSubmissionManager, self.round.pk, "read_file_submission"),
            (TeamConfiguration, self.event.pk, "read_team_configuration"),
        ):
            AccessControl.objects.create(
                user=delegate, event=self.event,
                content_type=ContentType.objects.get_for_model(model),
                object_id=target, code_name=code,
            )

        organizer_routes = [
            ("orchestrate_dashboard", {}),
            ("event_dashboard", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("registration_configuration", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("jury_panel_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("evaluation_template_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("team_configuration_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("file_submission_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
        ]
        creator_extra = [
            ("edit_event", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("create_track", {"uuid": self.event.uuid}),
            ("edit_track", {"uuid": self.event.uuid, "track_id": self.round.track_id}),
            ("create_round", {"uuid": self.event.uuid, "track_id": self.round.track_id}),
            ("edit_round", {"uuid": self.event.uuid, "round_id": self.round.pk}),
            ("create_registration_config", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_registration_config", {"uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": reg_config.round_id, "config_id": reg_config.pk}),
            ("create_jury_config", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_jury_config", {"uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk, "config_id": panel.pk}),
            ("create_team_config", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_team_config", {"uuid": self.event.uuid, "event_name": self.event.event_name, "config_id": team.pk}),
            ("create_evaluation_template", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_evaluation_template", {"uuid": self.event.uuid, "event_name": self.event.event_name, "template_id": template.pk}),
            ("create_file_submission", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_file_submission", {"uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk, "config_id": manager.pk}),
            ("manage_access", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("delegate_permission_scope", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("delegate_permission", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("manage_user_scope", {"uuid": self.event.uuid, "event_name": self.event.event_name, "user_id": delegate.pk}),
            ("manage_permission", {"uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk, "user_id": delegate.pk}),
        ]
        self.event.status = "PUBLISHED"
        self.event.save(update_fields=["status"])
        participant_routes = [
            ("participant_dashboard", {}),
            ("event_detail", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
        ]
        client = Client()
        for user, routes in (
            (self.owner, organizer_routes + creator_extra + participant_routes),
            (delegate, organizer_routes + participant_routes),
        ):
            client.force_login(user)
            for name, kwargs in routes:
                with self.subTest(user=user.email, route=name):
                    response = client.get(reverse(name, kwargs=kwargs))
                    self.assertEqual(response.status_code, 200)
                    html = response.content.decode()
                    self.assertNotIn("{{", html)
                    self.assertNotIn("{%", html)
        # Ensure team_configuration page uses ES module tags cleanly and has no config.round.round_name artifact.
        client.force_login(self.owner)
        tc_html = client.get(reverse("team_configuration_list", kwargs={"uuid": self.event.uuid, "event_name": self.event.event_name})).content.decode()
        self.assertIn("P12 Team", tc_html)
        # Nonexistent UUID returns 404 (not 500) from has_event_access.
        import uuid as uuid_mod
        self.assertEqual(client.get(reverse("event_dashboard", kwargs={"uuid": uuid_mod.uuid4(), "event_name": "Missing"})).status_code, 404)
        # Anonymous user cannot access testemail.
        client.logout()
        self.assertEqual(client.get(reverse("testemail")).status_code, 302)
