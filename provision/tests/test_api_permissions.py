import json

from django.contrib.contenttypes.models import ContentType
from django.test import Client, TestCase

from identity.models import AccessControl
from identity.tests.factories import make_user
from provision.models import EvaluationTemplate, Event, JuryPanelConfiguration
from provision.tests.factories import make_event


class EvaluationTemplateApiPermissionTests(TestCase):
    def setUp(self):
        self.owner = make_user("template-owner@example.test")
        self.delegate = make_user("template-delegate@example.test")
        self.event = make_event(self.owner, name="Template Permission Event")
        self.client = Client()
        self.client.force_login(self.delegate)

    def grant(self, model, code="create_jury_panel"):
        AccessControl.objects.create(
            user=self.delegate,
            event=self.event,
            content_type=ContentType.objects.get_for_model(model),
            object_id=self.event.pk,
            code_name=code,
        )

    def post_template(self):
        return self.client.post(
            "/api/provision/evaluation-template/create/",
            json.dumps({"template_name": "New Template", "event_id": self.event.pk}),
            content_type="application/json",
        )

    def test_unrelated_content_type_does_not_grant_template_creation(self):
        self.grant(EvaluationTemplate)

        response = self.post_template()

        self.assertEqual(response.status_code, 403)
        self.assertFalse(EvaluationTemplate.objects.filter(event=self.event).exists())

    def test_jury_panel_permission_grants_template_creation(self):
        self.grant(JuryPanelConfiguration)

        response = self.post_template()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(EvaluationTemplate.objects.filter(event=self.event).exists())

    def test_completed_event_rejects_template_creation(self):
        from datetime import timedelta
        from django.utils import timezone
        self.event.event_end = timezone.now() - timedelta(days=1)
        self.event.save(update_fields=["event_end"])
        response = self.client.post(
            "/api/provision/evaluation-template/create/",
            json.dumps({"template_name": "Closed", "event_id": self.event.pk}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertFalse(EvaluationTemplate.objects.filter(event=self.event).exists())

    def test_non_finite_criteria_weight_is_rejected(self):
        self.grant(JuryPanelConfiguration)
        response = self.client.post(
            "/api/provision/evaluation-template/create/",
            json.dumps({"template_name": "NaN", "event_id": self.event.pk, "criteria_data": [
                {"title": "Clarity", "max_score": 10, "weightage": float("nan")},
            ]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EvaluationTemplate.objects.filter(event=self.event).exists())
