from datetime import timedelta
import json

from django.test import TestCase, Client
from django.contrib.auth.models import Group
from unittest.mock import patch
from django.utils import timezone
from django.urls import reverse

from identity.tests.factories import make_user
from identity.permissionservice import PermissionService
from provision.models import EvaluationCriteria, EvaluationTemplate, FileSubmissionConfiguration, FileSubmissionManager

from provision.forms import EventForm, EventRoundForm, TeamConfigurationForm, RegistrationConfigurationForm
from provision.tests.factories import make_event, make_round
from provision.models import Event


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

    def test_editing_criteria_and_file_configuration_keeps_existing_row_ids(self):
        owner = make_user("p13-owner@example.test")
        event = make_event(owner, name="Stable IDs")
        round_obj = make_round(event, name="Stable Round")
        template = EvaluationTemplate.objects.create(event=event, template_name="Rubric", creator=owner)
        criterion = EvaluationCriteria.objects.create(criteria_title="Original", creator=owner)
        template.criteria.add(criterion)
        manager = FileSubmissionManager.objects.create(round=round_obj, context="Files", creator=owner)
        file_config = FileSubmissionConfiguration.objects.create(
            file_submission_manager=manager, file_name="Original upload", file_mime="[]",
            max_file_size=5, upload_window_start=round_obj.round_start,
            upload_window_end=round_obj.round_end, creator=owner,
        )
        client = Client()
        client.force_login(owner)
        response = client.post(reverse("edit_evaluation_template", kwargs={
            "uuid": event.uuid, "event_name": event.event_name, "template_id": template.pk,
        }), {"template_name": "Rubric", "criteria_data": json.dumps([
            {"id": criterion.pk, "title": "Updated", "max_score": 20, "weightage": 1.5},
        ])})
        self.assertEqual(response.status_code, 302)
        criterion.refresh_from_db()
        self.assertEqual(criterion.criteria_title, "Updated")
        self.assertEqual(criterion.pk, template.criteria.get().pk)

        response = client.post(reverse("edit_file_submission", kwargs={
            "uuid": event.uuid, "event_name": event.event_name,
            "round_id": round_obj.pk, "config_id": manager.pk,
        }), {"context": "Files", "description": "", "file_configs_data": json.dumps([
            {"id": file_config.pk, "file_name": "Updated upload", "file_mime": [],
             "max_file_size": "8", "upload_window_start": round_obj.round_start.isoformat(),
             "upload_window_end": round_obj.round_end.isoformat()},
        ])})
        self.assertEqual(response.status_code, 302)
        file_config.refresh_from_db()
        self.assertEqual(file_config.file_name, "Updated upload")
        self.assertEqual(file_config.pk, manager.file_requirements.get().pk)

    def test_default_registration_is_not_set_up_until_its_window_is_edited(self):
        from provision.models import RegistrationConfiguration
        config = RegistrationConfiguration.objects.get(round__track__event=self.event)
        self.assertEqual(config.active_state(), "Not set up")

    def test_progressive_round_cannot_start_before_previous_round_ends(self):
        previous = make_round(self.event, name="Previous")
        payload = {
            "round_name": "Next", "round_description": "", "round_generic": "PROGRESSIVE",
            "round_mode": "OFFLINE", "round_start": previous.round_end - timedelta(hours=1),
            "round_end": previous.round_end + timedelta(hours=2), "round_venue": "Hall",
            "compulsory_participation": True, "previous_round_id": str(previous.pk),
        }
        self.assertFalse(EventRoundForm(payload, event=self.event, track=previous.track).is_valid())

    def test_completed_event_is_read_only_for_its_creator(self):
        owner = self.event.creator
        self.event.event_end = timezone.now() - timedelta(days=1)
        self.event.save(update_fields=["event_end"])
        self.assertFalse(PermissionService(owner).can_update_event(self.event.pk))
        client = Client()
        client.force_login(owner)
        response = client.get(reverse("edit_event", kwargs={"uuid": self.event.uuid, "event_name": self.event.event_name}))
        self.assertEqual(response.status_code, 403)

    def test_draft_event_is_hidden_until_owner_publishes_it(self):
        event = make_event(self.event.creator, name="Draft Visibility")
        client = Client()
        self.assertEqual(client.get(reverse("event_detail", kwargs={
            "uuid": event.uuid, "event_name": event.event_name,
        })).status_code, 404)
        client.force_login(event.creator)
        response = client.post(reverse("publish_event", kwargs={
            "uuid": event.uuid, "event_name": event.event_name,
        }))
        self.assertEqual(response.status_code, 302)
        event.refresh_from_db()
        self.assertEqual(event.status, "PUBLISHED")
        self.assertEqual(client.get(reverse("event_detail", kwargs={
            "uuid": event.uuid, "event_name": event.event_name,
        })).status_code, 200)

    def test_create_event_view_rejects_reversed_dates_before_creating(self):
        owner = make_user("invalid-event-owner@example.test")
        owner.groups.add(Group.objects.get_or_create(name="event_creator")[0])
        owner.groups.add(Group.objects.get_or_create(name="organizer")[0])
        client = Client()
        client.force_login(owner)
        start = timezone.now() + timedelta(days=4)
        with patch("orchestrate.views.create_files", return_value={"banner": None, "poster": None}):
            response = client.post(reverse("create_event"), {
                "event_name": "Rejected Event", "event_short_description": "",
                "event_long_description": "", "event_tags": "", "event_start": start.isoformat(),
                "event_end": (start - timedelta(days=1)).isoformat(), "event_venue": "Hall",
                "event_generic": "EXECUTION", "organizer_name": "Test", "file_details": "{}",
            })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Event.objects.filter(event_name="Rejected Event").exists())

    def test_valid_event_progressive_round_attendance_file_and_track_forms(self):
        from provision.forms import (
            AttendanceConfigurationForm, EventTrackForm, FileSubmissionConfigurationForm,
        )
        now = timezone.now()
        self.assertTrue(EventForm({
            "event_name": "Good Dates", "event_short_description": "", "event_long_description": "",
            "event_tags": "", "event_start": now + timedelta(days=2),
            "event_end": now + timedelta(days=4), "event_venue": "Hall",
            "event_generic": "EXECUTION", "organizer_name": "Team",
        }).is_valid())
        previous = make_round(self.event, name="Stage 1")
        self.assertTrue(EventRoundForm({
            "round_name": "Stage 2", "round_description": "", "round_generic": "PROGRESSIVE",
            "round_mode": "OFFLINE", "round_start": previous.round_end + timedelta(minutes=1),
            "round_end": self.event.event_end, "round_venue": "Hall",
            "compulsory_participation": True, "previous_round_id": str(previous.pk),
        }, event=self.event, track=previous.track).is_valid())
        # AttendanceConfigurationForm accepted & rejected.
        self.assertTrue(AttendanceConfigurationForm({
            "configuration_name": "Day 1", "attendance_window_start": self.round.round_start,
            "attendance_window_close": self.round.round_end.date(), "manual_override": False,
        }, round=self.round).is_valid())
        self.assertFalse(AttendanceConfigurationForm({
            "configuration_name": "Bad Day", "attendance_window_start": self.round.round_end,
            "attendance_window_close": (self.round.round_start - timedelta(days=1)).date(), "manual_override": False,
        }, round=self.round).is_valid())
        # FileSubmissionConfigurationForm accepted & rejected.
        self.assertTrue(FileSubmissionConfigurationForm({
            "file_name": "Deck", "file_description": "", "file_mime": '["application/pdf"]',
            "max_file_size": "5.00", "upload_window_start": self.round.round_start,
            "upload_window_end": self.round.round_end,
        }, round=self.round).is_valid())
        self.assertFalse(FileSubmissionConfigurationForm({
            "file_name": "Too Small", "file_description": "", "file_mime": '["application/pdf"]',
            "max_file_size": "0", "upload_window_start": self.round.round_start,
            "upload_window_end": self.round.round_end,
        }, round=self.round).is_valid())
        self.assertFalse(FileSubmissionConfigurationForm({
            "file_name": "Outside", "file_description": "", "file_mime": '["application/pdf"]',
            "max_file_size": "5.00", "upload_window_start": self.round.round_start,
            "upload_window_end": self.round.round_end + timedelta(days=2),
        }, round=self.round).is_valid())
        # EventTrackForm accepted & rejected.
        self.assertTrue(EventTrackForm({"track_name": "AI Track", "track_description": ""}).is_valid())
        self.assertFalse(EventTrackForm({"track_name": "   ", "track_description": ""}).is_valid())

    def test_accepted_and_rejected_event_track_attendance_file_and_progressive_forms(self):
        from provision.forms import AttendanceConfigurationForm, EventTrackForm, FileSubmissionConfigurationForm
        now = timezone.now()
        self.assertTrue(EventForm({
            "event_name": "Good Event", "event_short_description": "", "event_long_description": "",
            "event_tags": "", "event_start": now + timedelta(days=1),
            "event_end": now + timedelta(days=3), "event_venue": "Hall",
            "event_generic": "EXECUTION", "organizer_name": "Team",
        }).is_valid())
        previous = make_round(self.event, name="Prev")
        self.assertTrue(EventRoundForm({
            "round_name": "After Prev", "round_description": "", "round_generic": "PROGRESSIVE",
            "round_mode": "OFFLINE", "round_start": previous.round_end + timedelta(minutes=1),
            "round_end": previous.round_end + timedelta(hours=2), "round_venue": "Hall",
            "compulsory_participation": True, "previous_round_id": str(previous.pk),
        }, event=self.event, track=previous.track).is_valid())
        self.assertFalse(EventTrackForm({"track_name": "   ", "track_description": ""}).is_valid())
        self.assertTrue(EventTrackForm({"track_name": "Main Track", "track_description": ""}).is_valid())

        # AttendanceConfigurationForm accepted & rejected
        self.assertTrue(AttendanceConfigurationForm({
            "configuration_name": "Day 1",
            "attendance_window_start": self.round.round_start + timedelta(minutes=5),
            "attendance_window_close": self.round.round_end.date(),
            "manual_override": False,
        }, round=self.round).is_valid())
        self.assertFalse(AttendanceConfigurationForm({
            "configuration_name": "Bad Window",
            "attendance_window_start": self.round.round_end,
            "attendance_window_close": (self.round.round_start - timedelta(days=2)).date(),
            "manual_override": False,
        }, round=self.round).is_valid())

        # FileSubmissionConfigurationForm accepted & rejected
        self.assertTrue(FileSubmissionConfigurationForm({
            "file_name": "Deck", "file_description": "", "file_mime": '["application/pdf"]',
            "max_file_size": "5.00",
            "upload_window_start": self.round.round_start + timedelta(minutes=5),
            "upload_window_end": self.round.round_end - timedelta(minutes=5),
        }, round=self.round).is_valid())
        self.assertFalse(FileSubmissionConfigurationForm({
            "file_name": "Too Small", "file_description": "", "file_mime": '["application/pdf"]',
            "max_file_size": "0",
            "upload_window_start": self.round.round_start + timedelta(minutes=5),
            "upload_window_end": self.round.round_end - timedelta(minutes=5),
        }, round=self.round).is_valid())
        self.assertFalse(FileSubmissionConfigurationForm({
            "file_name": "Outside Round", "file_description": "", "file_mime": '["application/pdf"]',
            "max_file_size": "5.00",
            "upload_window_start": self.round.round_start - timedelta(days=1),
            "upload_window_end": self.round.round_end + timedelta(days=1),
        }, round=self.round).is_valid())

    def test_track_view_rejects_blank_name_and_edit_after_registration(self):
        from participate.models import Registration
        from provision.models import EventTrack
        owner = self.event.creator
        owner.groups.add(Group.objects.get_or_create(name="organizer")[0])
        client = Client()
        client.force_login(owner)
        resp = client.post(reverse("create_track", kwargs={"uuid": self.event.uuid}), {"track_name": "   "})
        self.assertEqual(resp.status_code, 400)
        Registration.objects.create(round=self.round, registrar=owner)
        edit_resp = client.post(reverse("edit_track", kwargs={"uuid": self.event.uuid, "track_id": self.round.track_id}), {
            "track_name": "Renamed Track",
        })
        self.assertEqual(edit_resp.status_code, 409)
        self.assertNotEqual(EventTrack.objects.get(pk=self.round.track_id).track_name, "Renamed Track")

    def test_valid_event_and_progressive_round_forms_are_accepted(self):
        now = timezone.now()
        event_form = EventForm({
            "event_name": "Valid Dates", "event_short_description": "", "event_long_description": "",
            "event_tags": "", "event_start": now + timedelta(days=1),
            "event_end": now + timedelta(days=5), "event_venue": "Hall",
            "event_generic": "EXECUTION", "organizer_name": "Team",
        })
        self.assertTrue(event_form.is_valid(), event_form.errors)
        previous = make_round(self.event, name="Prev")
        round_form = EventRoundForm({
            "round_name": "Next Valid", "round_description": "", "round_generic": "PROGRESSIVE",
            "round_mode": "OFFLINE", "round_start": previous.round_end + timedelta(minutes=30),
            "round_end": previous.round_end + timedelta(hours=2), "round_venue": "Hall",
            "compulsory_participation": True, "previous_round_id": str(previous.pk),
        }, event=self.event, track=previous.track)
        self.assertTrue(round_form.is_valid(), round_form.errors)

    def test_attendance_and_file_submission_forms_validate_windows_and_positive_size(self):
        from provision.forms import AttendanceConfigurationForm, FileSubmissionConfigurationForm
        att_ok = AttendanceConfigurationForm({
            "configuration_name": "Morning",
            "attendance_window_start": self.round.round_start + timedelta(minutes=10),
            "attendance_window_close": self.round.round_end.date(),
            "manual_override": False,
        }, round=self.round)
        self.assertTrue(att_ok.is_valid(), att_ok.errors)
        att_bad = AttendanceConfigurationForm({
            "configuration_name": "Bad Order",
            "attendance_window_start": self.round.round_end,
            "attendance_window_close": self.round.round_start.date() - timedelta(days=1),
            "manual_override": False,
        }, round=self.round)
        self.assertFalse(att_bad.is_valid())
        file_ok = FileSubmissionConfigurationForm({
            "file_name": "Slides", "file_description": "", "file_mime": "application/pdf",
            "max_file_size": "5.00",
            "upload_window_start": self.round.round_start,
            "upload_window_end": self.round.round_end,
        }, round=self.round)
        self.assertTrue(file_ok.is_valid(), file_ok.errors)
        file_bad = FileSubmissionConfigurationForm({
            "file_name": "Bad Size", "file_description": "", "file_mime": "application/pdf",
            "max_file_size": "0",
            "upload_window_start": self.round.round_start,
            "upload_window_end": self.round.round_end + timedelta(days=1),
        }, round=self.round)
        self.assertFalse(file_bad.is_valid())
        self.assertIn("max_file_size", file_bad.errors)
        self.assertIn("upload_window_end", file_bad.errors)

    def test_track_validation_and_registered_track_guard(self):
        from participate.models import Registration
        from provision.forms import EventTrackForm
        self.assertFalse(EventTrackForm({"track_name": "   "}).is_valid())
        self.assertTrue(EventTrackForm({"track_name": "Main Track"}).is_valid())
        owner = self.event.creator
        owner.groups.add(Group.objects.get_or_create(name="organizer")[0])
        client = Client()
        client.force_login(owner)
        resp = client.post(reverse("create_track", kwargs={"uuid": self.event.uuid}), {"track_name": "   "})
        self.assertEqual(resp.status_code, 400)
        Registration.objects.create(round=self.round, registrar=owner)
        resp = client.post(reverse("edit_track", kwargs={"uuid": self.event.uuid, "track_id": self.round.track_id}), {"track_name": "Renamed"})
        self.assertEqual(resp.status_code, 409)
