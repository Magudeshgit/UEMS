from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationMember, RoundFileSubmission
from participate.services.submissions import save_submission
from provision.models import (
    File, FileSubmissionConfiguration, FileSubmissionManager, RegistrationConfiguration,
    SupportFile, SupportFileEventConfiguration,
)
from provision.tests.factories import make_round


class SubmissionAccessTests(TestCase):
    def setUp(self):
        self.owner = make_user("p3-owner@example.test")
        self.user = make_user("p3-member@example.test", profile="internal")
        self.other = make_user("p3-outsider@example.test", profile="internal")
        self.round = make_round(creator=self.owner)
        self.manager = FileSubmissionManager.objects.create(round=self.round, context="Files", creator=self.owner)
        self.requirement = FileSubmissionConfiguration.objects.create(
            file_submission_manager=self.manager, file_name="Report", file_mime="application/pdf",
            max_file_size=1, upload_window_start=timezone.now() - timedelta(minutes=1),
            upload_window_end=timezone.now() + timedelta(minutes=1), creator=self.owner,
        )
        self.registration = Registration.objects.create(round=self.round, registrar=self.user)
        RegistrationMember.objects.create(registration=self.registration, round=self.round, user=self.user)

    def file(self, name="report.pdf", mime="application/pdf", size=100):
        return File.objects.create(
            original_name=name, generated_name=f"p3-{name}-{File.objects.count()}", purpose="submission",
            content_type=mime, file_size=size, presence_verified=True, creator=self.user,
        )

    def test_member_can_submit_and_replace_inside_window(self):
        first, second = self.file(), self.file("new.pdf")
        submission = save_submission(self.user, self.requirement.pk, first.pk)
        replaced = save_submission(self.user, self.requirement.pk, second.pk)
        submission.refresh_from_db()
        self.assertEqual(submission.pk, replaced.pk)
        self.assertEqual(submission.file_id, second.pk)
        self.assertEqual(submission.submitted_by_id, self.user.pk)

    def test_nonmember_late_wrong_type_and_oversize_are_rejected(self):
        file_obj = self.file()
        with self.assertRaises(PermissionDenied):
            save_submission(self.other, self.requirement.pk, file_obj.pk)
        self.requirement.upload_window_end = timezone.now() - timedelta(seconds=1)
        self.requirement.save(update_fields=["upload_window_end"])
        with self.assertRaisesMessage(ValidationError, "The submission window is closed."):
            save_submission(self.user, self.requirement.pk, file_obj.pk)
        self.requirement.upload_window_end = timezone.now() + timedelta(minutes=1)
        self.requirement.save(update_fields=["upload_window_end"])
        with self.assertRaisesMessage(ValidationError, "This file type is not allowed"):
            save_submission(self.user, self.requirement.pk, self.file("wrong.png", "image/png").pk)
        with self.assertRaisesMessage(ValidationError, "This file exceeds"):
            save_submission(self.user, self.requirement.pk, self.file("large.pdf", size=1024 * 1024 + 1).pk)
        self.assertFalse(RoundFileSubmission.objects.exclude(file__original_name="report.pdf").exists())

    def test_support_ack_registration_submission_and_organizer_download_journey(self):
        self.round.track.event.status = "PUBLISHED"
        self.round.track.event.save(update_fields=["status"])
        support = File.objects.create(
            original_name="terms.pdf", generated_name="p3-journey-terms", purpose="terms",
            content_type="application/pdf", file_size=10, presence_verified=True, creator=self.owner,
        )
        library = SupportFile.objects.create(file=support, user=self.owner)
        support_requirement = SupportFileEventConfiguration.objects.create(
            round=self.round, file=library, restrict_registration_until_download=True,
        )
        RegistrationMember.objects.filter(registration=self.registration).delete()
        self.registration.delete()
        self.client.force_login(self.user)
        ack_url = reverse("acknowledge_support_file", kwargs={"requirement_id": support_requirement.pk})
        self.assertEqual(self.client.post(ack_url).status_code, 200)
        RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(minutes=1),
            registration_end=timezone.now() + timedelta(minutes=10), allow_internal_registration=True,
        )
        response = self.client.post(reverse("register_individual", kwargs={"round_id": self.round.pk}))
        self.assertIn(response.status_code, (201, 302, 200))
        self.assertEqual(self.client.post(
            reverse("file_submission", kwargs={"requirement_id": self.requirement.pk}),
            {"file_id": self.file().pk},
        ).status_code, 201)
        self.client.force_login(self.owner)
        with patch("provision.views.get_presignedurl", return_value="https://storage.invalid/short"):
            download = self.client.get(reverse("download_file", kwargs={"file_id": RoundFileSubmission.objects.get().file_id}))
        self.assertEqual(download.status_code, 302)
