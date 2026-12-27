from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import SupportFileAcknowledgement
from participate.services.registration import _support_file_check
from provision.models import File, SupportFile, SupportFileEventConfiguration
from provision.tests.factories import make_round


class SupportFileRequirementTests(TestCase):
    def setUp(self):
        self.owner = make_user("p3-support-owner@example.test")
        self.user = make_user("p3-support-user@example.test", profile="internal")
        self.round = make_round(creator=self.owner)
        self.file = File.objects.create(
            original_name="terms.pdf", generated_name="p3-terms", purpose="support",
            content_type="application/pdf", file_size=20, presence_verified=True, creator=self.user,
        )
        self.library = SupportFile.objects.create(file=self.file, user=self.user, purpose="terms")
        self.requirement = SupportFileEventConfiguration.objects.create(
            round=self.round, file=self.library, restrict_registration_until_download=True,
        )

    def test_restricted_registration_needs_pre_registration_user_acknowledgement(self):
        self.assertIsNotNone(_support_file_check(self.user, self.round))
        SupportFileAcknowledgement.objects.create(
            support_file_requirement=self.requirement, user=self.user, registration=None, acknowledged=True,
        )
        self.assertIsNone(_support_file_check(self.user, self.round))

    def test_unrestricted_requirement_does_not_block_registration(self):
        self.requirement.restrict_registration_until_download = False
        self.requirement.save(update_fields=["restrict_registration_until_download"])
        self.assertIsNone(_support_file_check(self.user, self.round))

    def test_library_delete_refuses_attached_file_and_acknowledgement_is_user_scoped(self):
        self.client.force_login(self.user)
        delete_url = reverse("support_library_item", kwargs={"support_file_id": self.library.pk})
        self.assertEqual(self.client.delete(delete_url).status_code, 409)
        ack_url = reverse("acknowledge_support_file", kwargs={"requirement_id": self.requirement.pk})
        self.assertEqual(self.client.post(ack_url).status_code, 200)
        self.assertTrue(SupportFileAcknowledgement.objects.filter(
            support_file_requirement=self.requirement, user=self.user, registration__isnull=True,
            acknowledged=True,
        ).exists())
