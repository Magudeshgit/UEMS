import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from identity.models import AccessControl
from identity.tests.factories import make_user
from provision.models import (
    Event, EventRound, EvaluationTemplate, FileSubmissionManager,
    JuryPanelConfiguration, RegistrationConfiguration, TeamConfiguration,
)


class PhaseOneOrganizerJourneyTests(TestCase):
    def test_create_configure_delegate_and_edit(self):
        owner = make_user("journey-owner@example.test")
        owner.groups.add(Group.objects.get_or_create(name="event_creator")[0])
        owner.groups.add(Group.objects.get_or_create(name="organizer")[0])
        client = Client()
        client.force_login(owner)
        start = timezone.now() + timedelta(days=2)
        end = start + timedelta(days=5)
        payload = {
            "event_name": "Phase One Journey", "event_short_description": "",
            "event_long_description": "", "event_tags": "", "event_start": start.isoformat(),
            "event_end": end.isoformat(), "event_venue": "Test Hall", "event_generic": "EXECUTION",
            "organizer_name": "Test Team", "file_details": "{}",
        }
        with patch("orchestrate.views.create_files", return_value={"banner": None, "poster": None}):
            response = client.post(reverse("create_event"), payload)
        self.assertEqual(response.status_code, 302)
        event = Event.objects.get(event_name="Phase One Journey")
        round_obj = EventRound.objects.get(track__event=event)

        response = client.post(reverse("create_team_config", kwargs={"uuid": event.uuid, "event_name": event.event_name}), {
            "team_configuration_name": "Journey Teams", "min_team_size": "2", "max_team_size": "4",
        })
        self.assertEqual(response.status_code, 302)
        team = TeamConfiguration.objects.get(event=event)

        response = client.post(reverse("create_evaluation_template", kwargs={"uuid": event.uuid, "event_name": event.event_name}), {
            "template_name": "Journey Rubric", "criteria_data": json.dumps([{"title": "Clarity", "max_score": 10, "weightage": 1}]),
        })
        self.assertEqual(response.status_code, 302)
        template = EvaluationTemplate.objects.get(event=event)

        response = client.post(reverse("create_jury_config", kwargs={"uuid": event.uuid, "event_name": event.event_name}), {
            "round_id": round_obj.pk, "jury_panel_name": "Journey Jury",
            "judging_window_start": start.isoformat(), "judging_window_end": end.isoformat(),
            "evaluation_template": template.pk, "manual_override": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(JuryPanelConfiguration.objects.filter(round=round_obj).exists())

        response = client.post(reverse("create_file_submission", kwargs={"uuid": event.uuid, "event_name": event.event_name}), {
            "round_id": round_obj.pk, "context": "Journey upload", "file_configs_data": "[]",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(FileSubmissionManager.objects.filter(round=round_obj).exists())
        self.assertTrue(RegistrationConfiguration.objects.filter(round=round_obj).exists())

        reg = RegistrationConfiguration.objects.get(round=round_obj)
        reg_start = round_obj.round_start + timedelta(minutes=15)
        reg_end = round_obj.round_end - timedelta(minutes=15)
        response = client.post(reverse("edit_registration_config", kwargs={
            "uuid": event.uuid, "event_name": event.event_name,
            "round_id": round_obj.pk, "config_id": reg.pk,
        }), {
            "registration_start": reg_start.isoformat(), "registration_end": reg_end.isoformat(),
            "max_participants": "50", "team_configuration": str(team.pk),
            "allow_internal_registration": "on",
        })
        self.assertEqual(response.status_code, 302)
        reg.refresh_from_db()
        self.assertNotEqual(reg.active_state(), "Not set up")

        manager = FileSubmissionManager.objects.get(round=round_obj)
        self.assertEqual(client.get(reverse("edit_file_submission", kwargs={
            "uuid": event.uuid, "event_name": event.event_name,
            "round_id": round_obj.pk, "config_id": manager.pk,
        })).status_code, 200)

        delegate = make_user("journey-delegate@example.test")
        event_type = ContentType.objects.get_for_model(Event)
        AccessControl.objects.create(user=delegate, event=event, content_type=event_type,
                                     object_id=event.pk, code_name="read_event_config")
        AccessControl.objects.create(user=delegate, event=event,
                                     content_type=ContentType.objects.get_for_model(TeamConfiguration),
                                     object_id=event.pk, code_name="update_team_configuration")
        AccessControl.objects.create(user=delegate, event=event,
                                     content_type=ContentType.objects.get_for_model(TeamConfiguration),
                                     object_id=event.pk, code_name="read_team_configuration")
        client.force_login(delegate)
        for route in ("event_dashboard", "registration_configuration", "jury_panel_list", "evaluation_template_list", "team_configuration_list", "file_submission_list"):
            with self.subTest(route=route):
                response = client.get(reverse(route, kwargs={"uuid": event.uuid, "event_name": event.event_name}))
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("{{", response.content.decode())
                self.assertNotIn("{%", response.content.decode())
        response = client.post(reverse("edit_team_config", kwargs={"uuid": event.uuid, "event_name": event.event_name, "config_id": team.pk}), {
            "team_configuration_name": "Delegate Updated Team", "min_team_size": "2", "max_team_size": "5",
        })
        self.assertEqual(response.status_code, 302)
        team.refresh_from_db()
        self.assertEqual(team.max_team_size, 5)
