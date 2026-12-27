from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from audit.models import AuditEntry
from identity.tests.factories import make_user
from orchestrate.models import Evaluation, EvaluationScore
from orchestrate.services.evaluations import save_evaluation
from orchestrate.services.results import publish_results, set_progression
from participate.models import Registration, RegistrationMember
from provision.models import EvaluationCriteria, EvaluationTemplate, JuryPanelConfiguration
from provision.tests.factories import make_event, make_round


class PhaseSixActionAuditTests(TestCase):
    def test_score_submission_advancement_and_publish_each_write_one_audit_entry(self):
        owner = make_user("p6-action-owner@example.test")
        juror = make_user("p6-action-juror@example.test")
        member = make_user("p6-action-member@example.test")
        event = make_event(owner, name="Audit actions")
        round_obj = make_round(event)
        registration = Registration.objects.create(round=round_obj, registrar=member)
        RegistrationMember.objects.create(registration=registration, round=round_obj, user=member)
        template = EvaluationTemplate.objects.create(event=event, template_name="Rubric", creator=owner)
        criterion = EvaluationCriteria.objects.create(criteria_title="Quality", max_score=10, creator=owner)
        template.criteria.add(criterion)
        now = timezone.now()
        panel = JuryPanelConfiguration.objects.create(
            round=round_obj, jury_panel_name="Panel", evaluation_template=template,
            judging_window_start=now - timedelta(hours=1), judging_window_end=now + timedelta(hours=1), creator=owner,
        )
        panel.juries.add(juror)
        evaluation = save_evaluation(juror, panel, registration, {criterion.pk: 8}, submitted=True)
        save_evaluation(juror, panel, registration, {criterion.pk: 8}, submitted=True)
        self.assertEqual(AuditEntry.objects.filter(action="evaluation.submit").count(), 1)
        self.assertEqual(Evaluation.objects.count(), 1)
        self.assertEqual(EvaluationScore.objects.count(), 1)
        set_progression(owner, registration, round_obj, "QUALIFIED", member)
        self.assertEqual(AuditEntry.objects.filter(action="advancement.set").count(), 1)
        with patch("orchestrate.services.results.notify"):
            publish_results(owner, round_obj)
        self.assertEqual(AuditEntry.objects.filter(action="results.publish").count(), 1)

