from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationMember, RoundFileSubmission, Team
from provision.models import File, FileSubmissionConfiguration, FileSubmissionManager, JuryPanelConfiguration
from provision.tests.factories import make_round


class RoundSubmissionAccessTests(TestCase):
    def setUp(self):
        self.owner = make_user("p3-access-owner@example.test")
        self.other_owner = make_user("p3-access-other-owner@example.test")
        self.juror = make_user("p3-access-juror@example.test")
        self.outsider = make_user("p3-access-outsider@example.test")
        self.participant = make_user("p3-access-participant@example.test", profile="internal")
        self.round = make_round(creator=self.owner)
        self.manager = FileSubmissionManager.objects.create(round=self.round, context="Files", creator=self.owner)
        self.requirement = FileSubmissionConfiguration.objects.create(
            file_submission_manager=self.manager, file_name="Report", file_mime="application/pdf",
            max_file_size=2, upload_window_start=timezone.now() - timedelta(days=1),
            upload_window_end=timezone.now() + timedelta(days=1), creator=self.owner,
        )
        self.file = File.objects.create(
            original_name="report.pdf", generated_name="p3-access-file", purpose="submission",
            content_type="application/pdf", file_size=10, presence_verified=True, creator=self.participant,
        )
        registration = Registration.objects.create(round=self.round, registrar=self.participant)
        RegistrationMember.objects.create(registration=registration, round=self.round, user=self.participant)
        RoundFileSubmission.objects.create(
            registration=registration, file_submission_requirement=self.requirement,
            file=self.file, submitted_by=self.participant,
        )
        panel = JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="Panel", judging_window_start=timezone.now() - timedelta(days=1),
            judging_window_end=timezone.now() + timedelta(days=1), creator=self.owner,
        )
        panel.juries.add(self.juror)

    def test_organizer_and_assigned_juror_can_list_and_download(self):
        url = reverse("round_submissions", kwargs={"round_id": self.round.pk})
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).json()["submissions"][0]["submitted"], True)
        self.client.force_login(self.juror)
        self.assertEqual(self.client.get(url).status_code, 200)
        download = reverse("download_file", kwargs={"file_id": self.file.pk})
        with patch("provision.views.get_presignedurl", return_value="https://storage.invalid/short"):
            self.assertEqual(self.client.get(download).status_code, 302)

    def test_other_event_owner_and_unassigned_juror_are_denied(self):
        url = reverse("round_submissions", kwargs={"round_id": self.round.pk})
        self.client.force_login(self.other_owner)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(url).status_code, 403)
        own_team = Team.objects.create(team_name="Other Team", team_lead=self.outsider, creator=self.outsider)
        other_registration = Registration.objects.create(
            round=self.round, registrar=self.outsider, team=own_team,
        )
        RegistrationMember.objects.create(
            registration=other_registration, round=self.round, user=self.outsider,
        )
        download = reverse("download_file", kwargs={"file_id": self.file.pk})
        self.assertEqual(self.client.get(download).status_code, 403)


class UnconfirmedUploadCleanupTests(TestCase):
    def test_cleanup_is_scheduled_hourly(self):
        from django.conf import settings
        self.assertEqual(
            settings.CELERY_BEAT_SCHEDULE["cleanup-unconfirmed-uploads"]["schedule"], 3600.0,
        )

    def test_cleanup_deletes_only_unconfirmed_objects_older_than_24_hours(self):
        owner = make_user("p3-cleanup@example.test")
        old = File.objects.create(
            original_name="old.pdf", generated_name="p3-old", purpose="upload", file_size=1,
            creator=owner, presence_verified=False,
        )
        recent = File.objects.create(
            original_name="new.pdf", generated_name="p3-new", purpose="upload", file_size=1,
            creator=owner, presence_verified=False,
        )
        verified = File.objects.create(
            original_name="ok.pdf", generated_name="p3-ok", purpose="upload", file_size=1,
            creator=owner, presence_verified=True,
        )
        File.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(hours=25))
        with patch("provision.tasks.s3_client.delete_object") as delete:
            from provision.tasks import cleanup_unconfirmed_uploads
            self.assertEqual(cleanup_unconfirmed_uploads(), 1)
        self.assertFalse(File.objects.filter(pk=old.pk).exists())
        self.assertTrue(File.objects.filter(pk=recent.pk, presence_verified=False).exists())
        self.assertTrue(File.objects.filter(pk=verified.pk).exists())
        delete.assert_called_once_with(Bucket="uems", Key="p3-old")
