import csv
import io
from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.models import AccessControl
from identity.tests.factories import make_user
from participate.models import AttendanceLog, Registration, RegistrationMember, RegistrationRequest, RoundFileSubmission
from orchestrate.models import Evaluation, EvaluationScore
from provision.models import (
    AttendanceConfiguration, EvaluationCriteria, EvaluationTemplate, File,
    FileSubmissionConfiguration, FileSubmissionManager, JuryPanelConfiguration,
)
from provision.tests.factories import make_event, make_round


class PhaseSixReportsTests(TestCase):
    def setUp(self):
        self.owner = make_user("p6-report-owner@example.test")
        self.member = make_user("=1+1@example.test", profile="internal")
        self.event = make_event(self.owner, name="Reports")
        self.round = make_round(self.event)
        self.registration = Registration.objects.create(round=self.round, registrar=self.member)
        RegistrationMember.objects.create(registration=self.registration, round=self.round, user=self.member)
        RegistrationRequest.objects.create(round=self.round, leader=self.member, team_name="Not confirmed")

    def test_registration_csv_excludes_pending_and_escapes_formulas(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("event_report", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "report_type": "registrations",
        }), {"round": self.round.pk, "format": "csv"})
        self.assertEqual(response.status_code, 200)
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][5], "'=1+1@example.test")

    def test_report_code_is_required_and_round_scoped(self):
        delegate = make_user("p6-report-delegate@example.test")
        self.client.force_login(delegate)
        kwargs = {"uuid": self.event.uuid, "event_name": self.event.event_name, "report_type": "registrations"}
        self.assertEqual(self.client.get(reverse("event_report", kwargs=kwargs), {"round": self.round.pk}).status_code, 403)
        AccessControl.objects.create(
            user=delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(self.round), object_id=self.round.pk,
            code_name="read_event_report", granted_by=self.owner,
        )
        response = self.client.get(reverse("event_report", kwargs=kwargs), {"round": self.round.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("event_report", kwargs=kwargs), {"round": self.round.pk, "format": "csv"}).status_code, 403)

    def test_attendance_evaluation_and_submission_reports_return_configured_rows(self):
        now = timezone.now()
        attendance = AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Checkin", attendance_window_start=now - timedelta(hours=1),
            attendance_window_close=now + timedelta(hours=1), creator=self.owner,
        )
        AttendanceLog.objects.create(
            attendance_configuration=attendance, registration=self.registration, user=self.member, check_in=now,
        )
        file = File.objects.create(original_name="work.pdf", generated_name="p6-work.pdf", file_size=100, creator=self.owner)
        manager = FileSubmissionManager.objects.create(round=self.round, context="Work", creator=self.owner)
        requirement = FileSubmissionConfiguration.objects.create(
            file_submission_manager=manager, file_name="Submission", file_mime="application/pdf", max_file_size=1,
            upload_window_start=now - timedelta(hours=1), upload_window_end=now + timedelta(hours=1), creator=self.owner,
        )
        RoundFileSubmission.objects.create(
            file_submission_requirement=requirement, registration=self.registration, file=file, submitted_by=self.member,
        )
        template = EvaluationTemplate.objects.create(event=self.event, template_name="Scorecard", creator=self.owner)
        criterion = EvaluationCriteria.objects.create(criteria_title="Design", creator=self.owner)
        template.criteria.add(criterion)
        panel = JuryPanelConfiguration.objects.create(
            round=self.round, jury_panel_name="Panel", evaluation_template=template, creator=self.owner,
            judging_window_start=now - timedelta(hours=1), judging_window_end=now + timedelta(hours=1),
        )
        evaluation = Evaluation.objects.create(
            panel=panel, juror=self.owner, registration=self.registration, status=Evaluation.Status.SUBMITTED,
        )
        EvaluationScore.objects.create(evaluation=evaluation, criteria=criterion, score=8)
        self.client.force_login(self.owner)
        from identity.models import Department
        department = Department.objects.get(name="Test Department")
        for kind in ("attendance", "evaluations", "submissions"):
            response = self.client.get(reverse("event_report", kwargs={
                "uuid": self.event.uuid, "event_name": self.event.event_name, "report_type": kind,
            }), {"round": self.round.pk, "department": department.pk})
            self.assertEqual(response.status_code, 200, kind)
            self.assertEqual(response.context["rows"].__len__(), 1, kind)
