import json
from datetime import timedelta

from django.test import Client, TestCase
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from provision.models import (
    Cohort, EvaluationCriteria, EvaluationTemplate, Event, EventRound, FileSubmissionManager,
    JuryPanelConfiguration, RegistrationConfiguration, RegistrationScopeMap, TeamConfiguration,
)
from participate.models import Registration
from provision.tests.factories import make_event, make_round


class LifecycleViewValidationTests(TestCase):
    def setUp(self):
        self.owner = make_user("p13-views-owner@example.test")
        self.event = make_event(self.owner, name="P13 Views")
        self.round = make_round(self.event, name="View Round")
        self.owner.groups.add(Group.objects.get_or_create(name="organizer")[0])
        self.client = Client()
        self.client.force_login(self.owner)

    def window(self, round_obj):
        return round_obj.round_start + timedelta(minutes=10), round_obj.round_end - timedelta(minutes=10)

    def test_registration_scope_refusal_does_not_save_the_config(self):
        config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=self.round.round_start,
            registration_end=self.round.round_end, max_participants=10,
        )
        start, end = self.window(self.round)
        response = self.client.post(reverse("edit_registration_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": config.pk,
        }), {
            "registration_start": start.isoformat(), "registration_end": end.isoformat(),
            "max_participants": "10", "scope_student[]": json.dumps({"dept": 99999, "yos": []}),
        })
        self.assertEqual(response.status_code, 400)
        config.refresh_from_db()
        self.assertEqual(config.registration_start, self.round.round_start)
        self.assertFalse(RegistrationScopeMap.objects.filter(registration_config=config).exists())

    def test_registration_rejects_cohort_owned_by_another_user(self):
        other = make_user("p13-other-cohort-owner@example.test")
        cohort = Cohort.objects.create(cohort_name="Private cohort", creator=other)
        start, end = self.window(self.round)
        response = self.client.post(reverse("create_registration_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {
            "round_id": str(self.round.pk), "registration_start": start.isoformat(),
            "registration_end": end.isoformat(), "max_participants": "10",
            "only_cohort_registration[]": str(cohort.pk),
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(RegistrationConfiguration.objects.filter(round=self.round).exists())

    def test_invalid_evaluation_criteria_does_not_create_template(self):
        response = self.client.post(reverse("create_evaluation_template", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {"template_name": "Invalid rubric", "criteria_data": json.dumps([
            {"title": "Clarity", "max_score": "bad", "weightage": 1},
        ])})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EvaluationTemplate.objects.filter(event=self.event, template_name="Invalid rubric").exists())

    def test_invalid_file_edit_does_not_change_manager(self):
        manager = FileSubmissionManager.objects.create(round=self.round, context="Original", creator=self.owner)
        response = self.client.post(reverse("edit_file_submission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": manager.pk,
        }), {"context": "Mutated", "file_configs_data": json.dumps([None])})
        self.assertEqual(response.status_code, 400)
        manager.refresh_from_db()
        self.assertEqual(manager.context, "Original")

    def test_cohort_selector_only_lists_the_current_users_library(self):
        own = Cohort.objects.create(cohort_name="Mine", creator=self.owner)
        other_user = make_user("p13-private-cohort@example.test")
        other = Cohort.objects.create(cohort_name="Not mine", creator=other_user)
        response = self.client.get(reverse("create_registration_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(response.context["cohorts"], [own], transform=lambda item: item)
        self.assertNotIn(other, response.context["cohorts"])

    def test_non_finite_criteria_weight_is_rejected_cleanly(self):
        response = self.client.post(reverse("create_evaluation_template", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {"template_name": "Not finite", "criteria_data": json.dumps([
            {"title": "Clarity", "max_score": 10, "weightage": float("nan")},
        ])})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EvaluationTemplate.objects.filter(event=self.event, template_name="Not finite").exists())

    def test_invalid_template_criterion_id_does_not_partially_update_template(self):
        template = EvaluationTemplate.objects.create(event=self.event, template_name="Original", creator=self.owner)
        criterion = EvaluationCriteria.objects.create(criteria_title="Original criterion", creator=self.owner)
        template.criteria.add(criterion)
        response = self.client.post(reverse("edit_evaluation_template", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "template_id": template.pk,
        }), {"template_name": "Changed", "criteria_data": json.dumps([
            {"id": criterion.pk, "title": "Changed criterion", "max_score": 10, "weightage": 1},
            {"id": criterion.pk + 9999, "title": "Foreign criterion", "max_score": 10, "weightage": 1},
        ])})
        self.assertEqual(response.status_code, 400)
        template.refresh_from_db()
        criterion.refresh_from_db()
        self.assertEqual(template.template_name, "Original")
        self.assertEqual(criterion.criteria_title, "Original criterion")

    def test_protected_template_delete_preserves_its_criteria(self):
        template = EvaluationTemplate.objects.create(event=self.event, template_name="Protected", creator=self.owner)
        criterion = EvaluationCriteria.objects.create(criteria_title="Keep me", creator=self.owner)
        template.criteria.add(criterion)
        JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="Protected panel", evaluation_template=template,
            judging_window_start=self.round.round_start, judging_window_end=self.round.round_end,
            creator=self.owner,
        )
        response = self.client.post(reverse("delete_evaluation_template", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "template_id": template.pk,
        }))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(EvaluationTemplate.objects.filter(pk=template.pk).exists())
        self.assertTrue(EvaluationCriteria.objects.filter(pk=criterion.pk).exists())

    def test_registered_team_configuration_cannot_be_edited(self):
        team = TeamConfiguration.objects.create(event=self.event, team_configuration_name="Original", creator=self.owner)
        RegistrationConfiguration.objects.create(
            round=self.round, registration_start=self.round.round_start,
            registration_end=self.round.round_end, max_participants=10, team_configuration=team,
        )
        Registration.objects.create(round=self.round, registrar=self.owner)
        response = self.client.post(reverse("edit_team_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "config_id": team.pk,
        }), {"team_configuration_name": "Changed", "min_team_size": "2", "max_team_size": "5"})
        self.assertEqual(response.status_code, 409)
        team.refresh_from_db()
        self.assertEqual(team.team_configuration_name, "Original")

    def test_malformed_event_file_metadata_returns_400_without_saving_event(self):
        response = self.client.post(reverse("edit_event", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {"event_name": "Mutated", "event_short_description": "", "event_long_description": "",
              "event_tags": "", "event_start": self.event.event_start.isoformat(),
              "event_end": self.event.event_end.isoformat(), "event_venue": "", "event_generic": "PUBLIC",
              "organizer_name": "Organizer", "macroevent_id": "", "file_details": "[]"})
        self.assertEqual(response.status_code, 400)
        self.event.refresh_from_db()
        self.assertNotEqual(self.event.event_name, "Mutated")

    def test_participant_backed_registration_config_cannot_be_edited_or_deleted(self):
        config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=self.round.round_start,
            registration_end=self.round.round_end, max_participants=10,
        )
        Registration.objects.create(round=self.round, registrar=self.owner)
        start, end = self.window(self.round)
        edit_response = self.client.post(reverse("edit_registration_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": config.pk,
        }), {"registration_start": start.isoformat(), "registration_end": end.isoformat(), "max_participants": "20"})
        delete_response = self.client.post(reverse("delete_registration_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": config.pk,
        }))
        self.assertEqual(edit_response.status_code, 409)
        self.assertEqual(delete_response.status_code, 409)
        self.assertTrue(RegistrationConfiguration.objects.filter(pk=config.pk).exists())

    def test_registered_round_cannot_be_structurally_edited(self):
        Registration.objects.create(round=self.round, registrar=self.owner)
        start, end = self.window(self.round)
        response = self.client.post(reverse("edit_round", kwargs={
            "uuid": self.event.uuid, "round_id": self.round.pk,
        }), {"round_name": "Changed", "round_generic": "PUBLIC", "round_mode": "OFFLINE",
              "round_start": start.isoformat(), "round_end": end.isoformat(), "round_venue": "Hall",
              "compulsory_participation": "on", "file_details": "{}"})
        self.assertEqual(response.status_code, 409)

    def test_registered_file_submission_settings_cannot_be_edited_or_deleted(self):
        manager = FileSubmissionManager.objects.create(round=self.round, context="Original", creator=self.owner)
        Registration.objects.create(round=self.round, registrar=self.owner)
        edit_response = self.client.post(reverse("edit_file_submission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": manager.pk,
        }), {"context": "Changed", "file_configs_data": "[]"})
        delete_response = self.client.post(reverse("delete_file_submission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": manager.pk,
        }))
        self.assertEqual(edit_response.status_code, 409)
        self.assertEqual(delete_response.status_code, 409)
        manager.refresh_from_db()
        self.assertEqual(manager.context, "Original")

    def test_malformed_round_file_details_returns_400(self):
        start, end = self.window(self.round)
        response = self.client.post(reverse("create_round", kwargs={
            "uuid": self.event.uuid, "track_id": self.round.track_id,
        }), {"round_name": "New Round", "round_description": "", "round_generic": "PUBLIC",
              "round_mode": "OFFLINE", "round_start": start.isoformat(), "round_end": end.isoformat(),
              "round_venue": "Hall", "file_details": "{"})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EventRound.objects.filter(track=self.round.track, round_name="New Round").exists())

    def test_completed_event_cannot_be_deleted_or_published(self):
        self.event.event_end = timezone.now() - timedelta(days=1)
        self.event.save(update_fields=["event_end"])
        delete_response = self.client.post(reverse("delete_event", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }))
        publish_response = self.client.post(reverse("publish_event", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }))
        self.assertEqual(delete_response.status_code, 403)
        self.assertEqual(publish_response.status_code, 409)
        self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())

    def test_round_form_accepts_zero_previous_round_and_rejects_foreign_template_in_jury_form(self):
        from provision.forms import EventRoundForm, JuryPanelConfigurationForm
        start, end = self.window(self.round)
        form = EventRoundForm({
            "round_name": "Zero Prev", "round_description": "", "round_generic": "PUBLIC",
            "round_mode": "OFFLINE", "round_start": start.isoformat(), "round_end": end.isoformat(),
            "round_venue": "Hall", "previous_round_id": "0",
        }, event=self.event, track=self.round.track)
        self.assertTrue(form.is_valid(), form.errors)
        other_owner = make_user("p13-foreign-tpl@example.test")
        other_event = make_event(other_owner, name="Foreign Event")
        foreign_template = EvaluationTemplate.objects.create(event=other_event, template_name="Foreign", creator=other_owner)
        jury_form = JuryPanelConfigurationForm({
            "jury_panel_name": "Panel", "judging_window_start": start.isoformat(),
            "judging_window_end": end.isoformat(), "evaluation_template": str(foreign_template.pk),
        }, round=self.round)
        self.assertFalse(jury_form.is_valid())
        self.assertIn("evaluation_template", jury_form.errors)

    def test_invalid_edit_registration_and_jury_post_preserve_full_template_context(self):
        config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=self.round.round_start,
            registration_end=self.round.round_end, max_participants=10,
        )
        reg_resp = self.client.post(reverse("edit_registration_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": config.pk,
        }), {"registration_start": self.round.round_end.isoformat(), "registration_end": self.round.round_start.isoformat(), "max_participants": "10"})
        self.assertEqual(reg_resp.status_code, 400)
        for key in ("team_configs", "depts", "yos", "scope_prefill", "cohorts", "selected_cohort_ids"):
            self.assertIn(key, reg_resp.context)

        panel = JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="Panel",
            judging_window_start=self.round.round_start, judging_window_end=self.round.round_end,
            creator=self.owner,
        )
        jury_resp = self.client.post(reverse("edit_jury_config", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round.pk, "config_id": panel.pk,
        }), {"jury_panel_name": "Panel", "judging_window_start": self.round.round_end.isoformat(), "judging_window_end": self.round.round_start.isoformat()})
        self.assertEqual(jury_resp.status_code, 400)
        self.assertIn("juries_data_json", jury_resp.context)
        self.assertIn("invited_data_json", jury_resp.context)
