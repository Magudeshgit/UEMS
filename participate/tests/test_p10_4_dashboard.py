from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import (
    AttendanceLog, Registration, RegistrationInvite, RegistrationMember, RegistrationRequest,
    RoundFileSubmission,
)
from provision.models import (
    AttendanceConfiguration, Event, FileSubmissionConfiguration, FileSubmissionManager,
    RegistrationConfiguration, TeamConfiguration,
)
from orchestrate.models import ProgressionState
from provision.tests.factories import make_event, make_round


class PhaseTenDashboardNextStepTests(TestCase):

    def setUp(self):
        self.owner = make_user("p10-dash-owner@example.test")
        self.user = make_user("p10-dash-user@example.test", profile="internal")
        self.event = make_event(self.owner, name="P10 Dashboard Event")
        self.event.status = "PUBLISHED"
        self.event.save(update_fields=["status"])
        self.round = make_round(self.event, name="Dashboard Round")
        self.registration = Registration.objects.create(round=self.round, registrar=self.user)
        RegistrationMember.objects.create(registration=self.registration, round=self.round, user=self.user)
        self.client.force_login(self.user)

    def test_next_step_is_results_when_only_published_result_is_pending(self):
        self.round.results_published_at = timezone.now()
        self.round.save(update_fields=["results_published_at"])
        ProgressionState.objects.create(registration=self.registration, round=self.round, status="QUALIFIED")
        response = self.client.get(reverse("participant_dashboard"))
        self.assertEqual(response.context["next_step"]["kind"], "result")
        self.assertEqual(response.context["next_step"]["url"], reverse("participant_results", kwargs={"round_id": self.round.pk}))
        result_page = self.client.get(response.context["next_step"]["url"])
        self.assertEqual(result_page.status_code, 200)
        self.assertContains(result_page, "Qualified")
        self.assertNotContains(result_page, "Score")

    def test_results_page_is_private_to_registered_members(self):
        self.round.results_published_at = timezone.now()
        self.round.save(update_fields=["results_published_at"])
        ProgressionState.objects.create(registration=self.registration, round=self.round, status="QUALIFIED")
        other = make_user("p10-not-registered@example.test", profile="internal")
        self.client.force_login(other)
        response = self.client.get(reverse("participant_results", kwargs={"round_id": self.round.pk}))
        self.assertEqual(response.status_code, 404)

    def test_next_step_is_attendance_when_window_is_open_and_no_check_in_exists(self):
        now = timezone.now()
        AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Check in", attendance_window_start=now - timedelta(hours=1),
            attendance_window_close=now + timedelta(hours=1), creator=self.owner,
        )
        response = self.client.get(reverse("participant_dashboard"))
        self.assertEqual(response.context["next_step"]["kind"], "attendance")

    def test_next_step_is_upload_while_a_required_submission_is_due(self):
        now = timezone.now()
        manager = FileSubmissionManager.objects.create(round=self.round, context="Pitch", creator=self.owner)
        FileSubmissionConfiguration.objects.create(
            file_submission_manager=manager, file_name="Pitch deck", file_mime="application/pdf",
            max_file_size=10, upload_window_start=now - timedelta(hours=1),
            upload_window_end=now + timedelta(days=1), creator=self.owner,
        )
        response = self.client.get(reverse("participant_dashboard"))
        self.assertEqual(response.context["next_step"]["kind"], "upload")

    def test_dashboard_priority_falls_through_upload_attendance_then_result(self):
        now = timezone.now()
        manager = FileSubmissionManager.objects.create(round=self.round, context="Pitch", creator=self.owner)
        requirement = FileSubmissionConfiguration.objects.create(
            file_submission_manager=manager, file_name="Pitch deck", file_mime="application/pdf",
            max_file_size=10, upload_window_start=now - timedelta(hours=1),
            upload_window_end=now + timedelta(days=1), creator=self.owner,
        )
        attendance = AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Check in", attendance_window_start=now - timedelta(hours=1),
            attendance_window_close=now + timedelta(hours=1), creator=self.owner,
        )
        self.round.results_published_at = now
        self.round.save(update_fields=["results_published_at"])
        ProgressionState.objects.create(registration=self.registration, round=self.round, status="QUALIFIED")
        self.assertEqual(self.client.get(reverse("participant_dashboard")).context["next_step"]["kind"], "upload")
        from provision.models import File
        file_obj = File.objects.create(
            original_name="pitch.pdf", generated_name="p10-pitch.pdf", file_size=128,
            creator=self.user,
        )
        RoundFileSubmission.objects.create(
            registration=self.registration, file_submission_requirement=requirement,
            file=file_obj, submitted_by=self.user,
        )
        self.assertEqual(self.client.get(reverse("participant_dashboard")).context["next_step"]["kind"], "attendance")
        AttendanceLog.objects.create(
            attendance_configuration=attendance, registration=self.registration, user=self.user,
            check_in=now,
        )
        self.assertEqual(self.client.get(reverse("participant_dashboard")).context["next_step"]["kind"], "result")

    def test_next_step_priority_is_invite_then_upload_then_attendance_then_result(self):
        now = timezone.now()
        manager = FileSubmissionManager.objects.create(round=self.round, context="Pitch", creator=self.owner)
        FileSubmissionConfiguration.objects.create(
            file_submission_manager=manager, file_name="Pitch deck", file_mime="application/pdf",
            max_file_size=10, upload_window_start=now - timedelta(hours=1),
            upload_window_end=now + timedelta(days=1), creator=self.owner,
        )
        AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Check in", attendance_window_start=now - timedelta(hours=1),
            attendance_window_close=now + timedelta(hours=1), creator=self.owner,
        )
        self.round.results_published_at = now
        self.round.save(update_fields=["results_published_at"])
        ProgressionState.objects.create(registration=self.registration, round=self.round, status="QUALIFIED")
        request_obj = RegistrationRequest.objects.create(round=self.round, leader=self.owner, team_name="Invited Team")
        RegistrationInvite.objects.create(request=request_obj, email=self.user.email, user=self.user)
        self.assertEqual(self.client.get(reverse("participant_dashboard")).context["next_step"]["kind"], "invite")
        invite = RegistrationInvite.objects.get(request=request_obj)
        invite.status = RegistrationInvite.Status.ACCEPTED
        invite.save(update_fields=["status", "updated_at"])
        self.assertEqual(self.client.get(reverse("participant_dashboard")).context["next_step"]["kind"], "upload")
