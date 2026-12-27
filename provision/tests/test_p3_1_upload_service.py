from botocore.exceptions import ClientError
from django.test import TestCase
from django.urls import reverse
from unittest.mock import patch

from identity.tests.factories import make_user
from provision.models import File
from provision.upload_grants import issue_upload_key


class UploadConfirmationTests(TestCase):
    def setUp(self):
        self.owner = make_user("p31-owner@example.test")
        self.other = make_user("p31-other@example.test")
        self.file = File.objects.create(
            original_name="report.pdf", generated_name=issue_upload_key(
                self.owner.pk, 12, "application/pdf",
            ), purpose="submission", file_size=12, creator=self.owner,
            content_type="application/pdf", public_viewable=False,
        )

    def confirm(self, response):
        from provision.services.uploads import confirm_upload
        with patch("provision.services.uploads.s3_client.head_object", return_value=response):
            return confirm_upload(self.file)

    def test_matching_head_metadata_marks_file_verified(self):
        self.assertTrue(self.confirm({"ContentLength": 12, "ContentType": "application/pdf"}))
        self.file.refresh_from_db()
        self.assertTrue(self.file.presence_verified)

    def test_missing_object_is_not_verified(self):
        from provision.services.uploads import confirm_upload
        error = ClientError({"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "HeadObject")
        with patch("provision.services.uploads.s3_client.head_object", side_effect=error):
            self.assertFalse(confirm_upload(self.file))
        self.file.refresh_from_db()
        self.assertFalse(self.file.presence_verified)

    def test_wrong_and_oversized_metadata_are_not_verified(self):
        self.assertFalse(self.confirm({"ContentLength": 13, "ContentType": "application/pdf"}))
        self.assertFalse(self.confirm({"ContentLength": 12, "ContentType": "image/png"}))
        self.file.refresh_from_db()
        self.assertFalse(self.file.presence_verified)

    def test_private_file_cannot_return_public_url(self):
        self.file.presence_verified = True
        self.file.save(update_fields=["presence_verified"])
        with self.assertRaises(PermissionError):
            self.file.get_public_url()

    def test_download_view_requires_file_permission_and_uses_short_lived_url(self):
        from provision.services.uploads import confirm_upload
        self.file.presence_verified = True
        self.file.save(update_fields=["presence_verified"])
        url = reverse("download_file", kwargs={"file_id": self.file.pk})
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.owner)
        with patch("provision.views.get_presignedurl", return_value="https://storage.invalid/signed") as signer:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "https://storage.invalid/signed")
        signer.assert_called_once_with(self.file.generated_name, "get_object", expires=300)
