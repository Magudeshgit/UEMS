from datetime import timedelta

from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from provision.models import (
    Event,
    EventTrack,
    EvaluationTemplate,
    FileSubmissionManager,
    JuryPanelConfiguration,
    RegistrationConfiguration,
    TeamConfiguration,
)
from provision.tests.factories import make_event


class OwnerWorkflowTests(TestCase):
    def setUp(self):
        self.owner = make_user("workflow-owner@example.test")
        organizer, _ = Group.objects.get_or_create(name="organizer")
        self.owner.groups.add(organizer)
        self.event = make_event(self.owner, name="Workflow Event")
        self.track = self.event.tracks.get(default_track=True)
        self.round = self.track.rounds.get(default_round=True)
        self.registration_config = RegistrationConfiguration.objects.get(round=self.round)
        now = timezone.now()
        self.team_config = TeamConfiguration.objects.create(
            event=self.event,
            team_configuration_name="Workflow Team",
            creator=self.owner,
        )
        self.template = EvaluationTemplate.objects.create(
            event=self.event,
            template_name="Workflow Template",
            creator=self.owner,
        )
        self.panel = JuryPanelConfiguration.objects.create(
            round=self.round,
            jury_panel_name="Workflow Panel",
            judging_window_start=now,
            judging_window_end=now + timedelta(days=1),
            creator=self.owner,
        )
        self.manager = FileSubmissionManager.objects.create(
            round=self.round,
            context="Workflow Submission",
            creator=self.owner,
        )
        self.client = Client()
        self.client.force_login(self.owner)

    def test_creator_can_open_existing_organizer_screens(self):
        screens = [
            ("event_dashboard", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("manage_access", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_event", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("create_track", {"uuid": self.event.uuid}),
            ("edit_track", {"uuid": self.event.uuid, "track_id": self.track.pk}),
            ("create_round", {"uuid": self.event.uuid, "track_id": self.track.pk}),
            ("edit_round", {"uuid": self.event.uuid, "round_id": self.round.pk}),
            ("registration_configuration", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("create_registration_config", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_registration_config", {
                "uuid": self.event.uuid, "event_name": self.event.event_name,
                "round_id": self.round.pk, "config_id": self.registration_config.pk,
            }),
            ("jury_panel_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("create_jury_config", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_jury_config", {
                "uuid": self.event.uuid, "event_name": self.event.event_name,
                "round_id": self.round.pk, "config_id": self.panel.pk,
            }),
            ("evaluation_template_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("create_evaluation_template", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_evaluation_template", {
                "uuid": self.event.uuid, "event_name": self.event.event_name,
                "template_id": self.template.pk,
            }),
            ("team_configuration_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("create_team_config", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("edit_team_config", {
                "uuid": self.event.uuid, "event_name": self.event.event_name,
                "config_id": self.team_config.pk,
            }),
            ("file_submission_list", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
            ("create_file_submission", {"uuid": self.event.uuid, "event_name": self.event.event_name}),
        ]

        for name, kwargs in screens:
            with self.subTest(screen=name):
                response = self.client.get(reverse(name, kwargs=kwargs))
                self.assertEqual(response.status_code, 200)

    def test_creator_can_edit_track_and_get_cannot_delete_it(self):
        edit_response = self.client.post(
            reverse("edit_track", kwargs={"uuid": self.event.uuid, "track_id": self.track.pk}),
            {"track_name": "Updated Track", "track_description": "Updated"},
        )
        self.assertEqual(edit_response.status_code, 302)
        self.track.refresh_from_db()
        self.assertEqual(self.track.track_name, "Updated Track")

        delete_response = self.client.get(
            reverse("delete_track", kwargs={"uuid": self.event.uuid, "track_id": self.track.pk})
        )
        self.assertEqual(delete_response.status_code, 405)
        self.assertTrue(EventTrack.objects.filter(pk=self.track.pk, event=self.event).exists())
