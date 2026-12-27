from django.test import TestCase
from unittest.mock import patch

from identity.tests.factories import make_user
from provision.fileHelper import create_files
from provision.models import File
from provision.upload_grants import issue_upload_key


class UploadGrantTests(TestCase):
    def setUp(self):
        self.owner = make_user("upload-owner@example.test")
        self.other = make_user("upload-other@example.test")
        self.key = issue_upload_key(self.owner.pk, 12)
        self.details = {
            self.key: {
                "original_name": "work.pdf",
                "filesize": 12,
                "purpose": "submission",
            }
        }

    @patch("provision.services.uploads.s3_client.head_object", return_value={"ContentLength": 12, "ContentType": "application/octet-stream"})
    def test_owner_can_create_file_from_issued_key(self, _head):
        files = create_files(self.details, self.owner)

        self.assertEqual(files["submission"].generated_name, self.key)
        self.assertEqual(files["submission"].file_size, 12)

    def test_another_user_cannot_reuse_upload_key(self):
        with self.assertRaisesMessage(ValueError, "Upload key was not issued to this user."):
            create_files(self.details, self.other)
        self.assertFalse(File.objects.exists())

    def test_submitted_size_must_match_upload_key(self):
        self.details[self.key]["filesize"] = 13
        with self.assertRaisesMessage(ValueError, "Submitted file size does not match its upload grant."):
            create_files(self.details, self.owner)
        self.assertFalse(File.objects.exists())
