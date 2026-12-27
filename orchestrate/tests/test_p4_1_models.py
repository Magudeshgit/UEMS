import json
from datetime import timedelta
from django.db import IntegrityError, transaction

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from orchestrate.models import Evaluation, EvaluationScore
from provision.models import EvaluationCriteria, EvaluationTemplate, JuryPanelConfiguration
from provision.tests.factories import make_event, make_round
from participate.models import Registration


class EvaluationModelTests(TestCase):
    def setUp(self):
        self.owner = make_user("p41-owner@example.test")
        self.juror = make_user("p41-juror@example.test")
        self.registration_user = make_user("p41-participant@example.test", profile="internal")
        self.event = make_event(self.owner, name="P4.1 Evaluation")
        self.round = make_round(self.event)
        self.panel = JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="Panel", judging_window_start=timezone.now() - timedelta(hours=1),
            judging_window_end=timezone.now() + timedelta(hours=1), creator=self.owner,
        )
        self.panel.juries.add(self.juror)
        self.registration = Registration.objects.create(round=self.round, registrar=self.registration_user)
        self.template = EvaluationTemplate.objects.create(event=self.event, template_name="Rubric", creator=self.owner)
        self.criterion = EvaluationCriteria.objects.create(
            criteria_title="Clarity", max_score=10, weightage=1, creator=self.owner,
        )
        self.template.criteria.add(self.criterion)
        self.panel.evaluation_template = self.template
        self.panel.save(update_fields=["evaluation_template"])

    def test_panel_without_template_cannot_be_scored(self):
        from orchestrate.services.evaluations import save_evaluation
        self.panel.evaluation_template = None
        self.panel.save(update_fields=["evaluation_template"])
        with self.assertRaisesMessage(ValidationError, "evaluation template"):
            save_evaluation(self.juror, self.panel, self.registration, {self.criterion.pk: 5}, submitted=True)
        self.assertFalse(Evaluation.objects.exists())

    def test_score_above_criterion_maximum_is_rejected(self):
        from orchestrate.services.evaluations import save_evaluation
        with self.assertRaisesMessage(ValidationError, "maximum score"):
            save_evaluation(self.juror, self.panel, self.registration, {self.criterion.pk: 11}, submitted=True)
        self.assertFalse(EvaluationScore.objects.exists())

    def test_criteria_maximum_must_be_positive(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EvaluationCriteria.objects.create(
                    criteria_title="Zero maximum", max_score=0, weightage=1, creator=self.owner,
                )

    def test_criteria_cannot_be_changed_after_scoring_begins(self):
        from orchestrate.services.evaluations import save_evaluation
        save_evaluation(self.juror, self.panel, self.registration, {self.criterion.pk: 5}, submitted=False)
        group, _ = Group.objects.get_or_create(name="organizer")
        self.owner.groups.add(group)
        self.client.force_login(self.owner)
        response = self.client.post(reverse("edit_evaluation_template", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "template_id": self.template.pk,
        }), {"template_name": "Changed", "criteria_data": json.dumps([
            {"id": self.criterion.pk, "title": "Changed criterion", "max_score": 12, "weightage": 1},
        ])})
        self.assertEqual(response.status_code, 409)
        self.criterion.refresh_from_db()
        self.assertEqual(self.criterion.max_score, 10)

