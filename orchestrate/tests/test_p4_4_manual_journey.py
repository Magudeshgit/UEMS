from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from orchestrate.models import Evaluation
from participate.models import Registration, RegistrationMember
from participate.services.registration import eligibility
from provision.models import EvaluationCriteria, EvaluationTemplate, JuryPanelConfiguration, RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class PublishedResultsJourneyTests(TestCase):
    def test_two_jurors_score_shortlist_publish_and_progression_opens(self):
        owner = make_user("p44-journey-owner@example.test")
        juror1 = make_user("p44-journey-juror1@example.test")
        juror2 = make_user("p44-journey-juror2@example.test")
        participant = make_user("p44-journey-participant@example.test", profile="internal")
        event = make_event(owner, name="Results Journey")
        current = make_round(event, name="Current Round")
        next_round = make_round(
            event, name="Next Round", round_generic="PROGRESSIVE", previous_round=current,
        )
        RegistrationConfiguration.objects.create(
            round=next_round, registration_start=timezone.now() - timedelta(minutes=2),
            registration_end=timezone.now() + timedelta(days=1), allow_internal_registration=True,
        )
        registration = Registration.objects.create(round=current, registrar=participant)
        RegistrationMember.objects.create(registration=registration, round=current, user=participant)
        template = EvaluationTemplate.objects.create(event=event, template_name="Rubric", creator=owner)
        criterion = EvaluationCriteria.objects.create(
            criteria_title="Quality", max_score=10, weightage=1, creator=owner,
        )
        template.criteria.add(criterion)
        panel = JuryPanelConfiguration.objects.create(
            round=current, jury_panel_name="Panel", evaluation_template=template, creator=owner,
            judging_window_start=timezone.now() - timedelta(minutes=2),
            judging_window_end=timezone.now() + timedelta(minutes=2),
        )
        panel.juries.add(juror1, juror2)

        score_url = reverse("judge_registration", kwargs={
            "panel_id": panel.pk, "registration_id": registration.pk,
        })
        self.client.force_login(juror1)
        first_score = self.client.post(score_url, {"action": "submit", f"score_{criterion.pk}": "8"})
        self.assertEqual(first_score.status_code, 200)
        self.client.force_login(juror2)
        second_score = self.client.post(score_url, {"action": "submit", f"score_{criterion.pk}": "10"})
        self.assertEqual(second_score.status_code, 200)
        self.assertEqual(Evaluation.objects.filter(panel=panel, registration=registration, status="SUBMITTED").count(), 2)

        self.client.force_login(owner)
        results_url = reverse("round_results", kwargs={
            "uuid": event.uuid, "event_name": event.event_name, "round_id": current.pk,
        })
        self.assertEqual(self.client.get(results_url).status_code, 200)
        shortlist = self.client.post(results_url, {
            "action": "top-n", "count": "1", f"attested_{registration.pk}": str(participant.pk),
        })
        self.assertEqual(shortlist.status_code, 302)
        with patch("orchestrate.services.results.notify") as notify:
            published = self.client.post(results_url, {"action": "publish"})
        self.assertEqual(published.status_code, 302)
        self.assertEqual(notify.call_count, 1)
        eligibility_result = eligibility(participant, next_round)
        self.assertTrue(eligibility_result.allowed, eligibility_result.reason)

        self.client.force_login(participant)
        dashboard = self.client.get(reverse("participant_dashboard"))
        self.assertContains(dashboard, "Qualified")
        self.assertNotContains(dashboard, "90.00")

