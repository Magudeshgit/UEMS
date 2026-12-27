from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from orchestrate.models import Evaluation
from orchestrate.services.evaluations import save_evaluation
from participate.models import Registration
from provision.models import EvaluationCriteria, EvaluationTemplate, JuryPanelConfiguration
from provision.tests.factories import make_event, make_round


class JurorWorkspaceTests(TestCase):
    def setUp(self):
        self.owner = make_user("p42-owner@example.test")
        self.juror = make_user("p42-juror@example.test")
        self.other_juror = make_user("p42-other-juror@example.test")
        self.participant = make_user("p42-participant@example.test", profile="internal")
        self.event = make_event(self.owner, name="P4.2 Workspace")
        self.round = make_round(self.event)
        self.registration = Registration.objects.create(round=self.round, registrar=self.participant)
        self.template = EvaluationTemplate.objects.create(event=self.event, template_name="Rubric", creator=self.owner)
        self.criteria = EvaluationCriteria.objects.create(criteria_title="Clarity", max_score=10, creator=self.owner)
        self.template.criteria.add(self.criteria)
        self.panel = JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="Panel", evaluation_template=self.template, creator=self.owner,
            judging_window_start=timezone.now() - timedelta(minutes=10),
            judging_window_end=timezone.now() + timedelta(minutes=10),
        )
        self.panel.juries.add(self.juror)

    def test_only_assigned_juror_sees_panel_and_registration(self):
        self.assertFalse(self.juror.groups.filter(name="organizer").exists())
        self.client.force_login(self.juror)
        response = self.client.get(reverse("judging_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.panel.jury_panel_name)
        url = reverse("judge_registration", kwargs={"panel_id": self.panel.pk, "registration_id": self.registration.pk})
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.other_juror)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_closed_window_rejected_and_manual_override_opens_it(self):
        self.panel.judging_window_start = timezone.now() - timedelta(days=2)
        self.panel.judging_window_end = timezone.now() - timedelta(days=1)
        self.panel.save(update_fields=["judging_window_start", "judging_window_end"])
        with self.assertRaises(PermissionDenied):
            save_evaluation(self.juror, self.panel, self.registration, {self.criteria.pk: 7}, submitted=True)
        self.panel.manual_override = True
        self.panel.save(update_fields=["manual_override"])
        self.assertEqual(
            save_evaluation(self.juror, self.panel, self.registration, {self.criteria.pk: 7}, submitted=True).status,
            Evaluation.Status.SUBMITTED,
        )

    def test_juror_can_save_draft_then_submit_from_the_workspace(self):
        self.client.force_login(self.juror)
        url = reverse("judge_registration", kwargs={"panel_id": self.panel.pk, "registration_id": self.registration.pk})
        draft = self.client.post(url, {"action": "draft", f"score_{self.criteria.pk}": "6", "comment": "Draft note"})
        self.assertEqual(draft.status_code, 200)
        evaluation = Evaluation.objects.get(panel=self.panel, juror=self.juror, registration=self.registration)
        self.assertEqual(evaluation.status, Evaluation.Status.DRAFT)
        submitted = self.client.post(url, {"action": "submit", f"score_{self.criteria.pk}": "8", "comment": "Final note"})
        self.assertEqual(submitted.status_code, 200)
        evaluation.refresh_from_db()
        self.assertEqual(evaluation.status, Evaluation.Status.SUBMITTED)

    def test_foreign_round_registration_and_other_jurors_scores_are_not_exposed(self):
        other_round = make_round(self.event, name="Other Round")
        other_registration = Registration.objects.create(round=other_round, registrar=self.participant)
        with self.assertRaises(PermissionDenied):
            save_evaluation(self.juror, self.panel, other_registration, {self.criteria.pk: 7}, submitted=True)
        other_evaluation = save_evaluation(
            self.juror, self.panel, self.registration, {self.criteria.pk: 7}, submitted=True,
        )
        self.client.force_login(self.other_juror)
        url = reverse("judge_registration", kwargs={"panel_id": self.panel.pk, "registration_id": self.registration.pk})
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotIn("scores", self.client.get(reverse("judging_dashboard")).content.decode().lower())
        self.assertTrue(Evaluation.objects.filter(pk=other_evaluation.pk).exists())

