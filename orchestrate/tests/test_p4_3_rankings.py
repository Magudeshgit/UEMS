from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from identity.tests.factories import make_user
from orchestrate.models import Evaluation, EvaluationScore
from orchestrate.services.evaluations import round_rankings
from participate.models import Registration
from provision.models import EvaluationCriteria, EvaluationTemplate, JuryPanelConfiguration
from provision.tests.factories import make_event, make_round


class RankingTests(TestCase):
    def setUp(self):
        self.owner = make_user("p43-owner@example.test")
        self.juror1 = make_user("p43-juror1@example.test")
        self.juror2 = make_user("p43-juror2@example.test")
        self.event = make_event(self.owner, name="P4.3 Ranking")
        self.round = make_round(self.event)
        self.template = EvaluationTemplate.objects.create(event=self.event, template_name="Rubric", creator=self.owner)
        self.criteria = [
            EvaluationCriteria.objects.create(criteria_title="Clarity", max_score=10, weightage=2, creator=self.owner),
            EvaluationCriteria.objects.create(criteria_title="Impact", max_score=10, weightage=1, creator=self.owner),
        ]
        self.template.criteria.add(*self.criteria)
        self.panel = JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="Panel", evaluation_template=self.template,
            judging_window_start=timezone.now() - timedelta(days=1),
            judging_window_end=timezone.now() + timedelta(days=1), creator=self.owner,
        )
        self.panel.juries.add(self.juror1, self.juror2)
        self.reg_a = Registration.objects.create(round=self.round, registrar=make_user("p43-a@example.test"))
        self.reg_b = Registration.objects.create(round=self.round, registrar=make_user("p43-b@example.test"))

    def evaluation(self, juror, registration, first, second, status=Evaluation.Status.SUBMITTED):
        evaluation = Evaluation.objects.create(
            panel=self.panel, juror=juror, registration=registration, status=status,
        )
        EvaluationScore.objects.bulk_create([
            EvaluationScore(evaluation=evaluation, criteria=criterion, score=score)
            for criterion, score in zip(self.criteria, (first, second))
        ])
        return evaluation

    def test_weighted_scores_mean_tie_rank_and_draft_exclusion(self):
        self.evaluation(self.juror1, self.reg_a, 10, 5)  # (1.0*2 + 0.5) / 3 = 83.33
        self.evaluation(self.juror2, self.reg_a, 7, 9)  # (0.7*2 + 0.9) / 3 = 76.67
        self.evaluation(self.juror1, self.reg_b, 8, 8)  # weighted total = 80
        self.evaluation(self.juror2, self.reg_b, 10, 10, status=Evaluation.Status.DRAFT)  # ignored
        rows = {row["registration"].pk: row for row in round_rankings(self.round)}
        self.assertEqual(rows[self.reg_a.pk]["score"], Decimal("80.00"))
        self.assertEqual(rows[self.reg_b.pk]["score"], Decimal("80.00"))
        self.assertEqual(rows[self.reg_a.pk]["rank"], rows[self.reg_b.pk]["rank"])
        self.assertEqual(rows[self.reg_a.pk]["submitted_jurors"], 2)
        self.assertEqual(rows[self.reg_b.pk]["submitted_jurors"], 1)
        self.assertTrue(rows[self.reg_b.pk]["incomplete"])

