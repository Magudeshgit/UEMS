import csv
import io

from django.db.models import Q

from participate.models import AttendanceLog, RegistrationMember, RoundFileSubmission
from orchestrate.models import Evaluation, EvaluationScore


REPORTS = {
    "registrations": ("read_event_report", "download_event_report", "Registrations"),
    "attendance": ("read_attendance_report", "download_attendance_report", "Participant attendance"),
    "evaluations": ("read_evaluation_report", "download_evaluation_report", "Jury evaluation sheets"),
    "submissions": ("read_file_submission_report", "download_file_submission_report", "File submissions"),
}


def _department_ids(queryset, department_id):
    if not department_id:
        return queryset
    return queryset.filter(
        Q(user__studentprofile__department_id=department_id)
        | Q(user__externalstudentprofile__department_id=department_id)
        | Q(user__facultyprofile__department_id=department_id)
    ).distinct()


def report_rows(report_type, round_ids, *, department_id=None):
    if report_type not in REPORTS:
        raise ValueError("Unknown report type.")
    if not round_ids:
        return []
    rows = []
    if report_type == "registrations":
        members = _department_ids(
            RegistrationMember.objects.filter(round_id__in=round_ids).select_related(
                "user", "registration__team", "round__track__event",
            ), department_id,
        ).order_by("round_id", "registration_id", "user_id")
        for member in members:
            rows.append({
                "event": member.round.track.event.event_name,
                "track": member.round.track.track_name,
                "round": member.round.round_name,
                "registration_id": member.registration_id,
                "participant": member.user.get_full_name() or member.user.email,
                "email": member.user.email,
                "team": member.registration.team.team_name if member.registration.team_id else "",
                "status": "Confirmed",
            })
    elif report_type == "attendance":
        logs = _department_ids(
            AttendanceLog.objects.filter(attendance_configuration__round_id__in=round_ids).select_related(
                "user", "attendance_configuration__round__track__event",
            ), department_id,
        ).order_by("attendance_configuration__round_id", "user_id")
        for log in logs:
            round_obj = log.attendance_configuration.round
            rows.append({
                "event": round_obj.track.event.event_name,
                "track": round_obj.track.track_name,
                "round": round_obj.round_name,
                "participant": log.user.get_full_name() or log.user.email,
                "email": log.user.email,
                "check_in": log.check_in,
                "check_out": log.check_out or "",
            })
    elif report_type == "evaluations":
        evaluations = Evaluation.objects.filter(
            panel__round_id__in=round_ids, status=Evaluation.Status.SUBMITTED,
        ).select_related("juror", "registration__round__track__event", "panel__round").prefetch_related(
            "scores__criteria",
        ).order_by("panel__round_id", "registration_id", "juror_id")
        for evaluation in evaluations:
            registration_members = list(RegistrationMember.objects.filter(
                registration=evaluation.registration,
            ).select_related("user"))
            users = [item.user for item in registration_members] or [evaluation.registration.registrar]
            if department_id and not any(_has_department(user, department_id) for user in users):
                continue
            round_obj = evaluation.panel.round
            score_text = "; ".join(
                f"{score.criteria.criteria_title}: {score.score}/{score.criteria.max_score}"
                for score in evaluation.scores.all()
            )
            rows.append({
                "event": round_obj.track.event.event_name,
                "track": round_obj.track.track_name,
                "round": round_obj.round_name,
                "registration_id": evaluation.registration_id,
                "juror": evaluation.juror.get_full_name() or evaluation.juror.email,
                "participant": ", ".join(user.get_full_name() or user.email for user in users),
                "scores": score_text,
                "comment": evaluation.comment,
            })
    else:
        submissions = RoundFileSubmission.objects.filter(
            file_submission_requirement__file_submission_manager__round_id__in=round_ids,
        ).select_related(
            "registration__round__track__event", "submitted_by", "file",
            "file_submission_requirement__file_submission_manager__round",
        ).order_by("registration__round_id", "registration_id", "pk")
        if department_id:
            participant_department = (
                Q(registration__members__user__studentprofile__department_id=department_id)
                | Q(registration__members__user__externalstudentprofile__department_id=department_id)
                | Q(registration__members__user__facultyprofile__department_id=department_id)
                | Q(registration__registrar__studentprofile__department_id=department_id)
                | Q(registration__registrar__externalstudentprofile__department_id=department_id)
                | Q(registration__registrar__facultyprofile__department_id=department_id)
            )
            submissions = submissions.filter(participant_department).distinct()
        for submission in submissions:
            round_obj = submission.registration.round
            rows.append({
                "event": round_obj.track.event.event_name,
                "track": round_obj.track.track_name,
                "round": round_obj.round_name,
                "registration_id": submission.registration_id,
                "participant": (submission.submitted_by.get_full_name() or submission.submitted_by.email)
                if submission.submitted_by else submission.registration.registrar.email,
                "requirement": submission.file_submission_requirement.file_name,
                "file": submission.file.original_name,
                "submitted_at": submission.timestamp,
            })
    return rows


def _has_department(user, department_id):
    return any(
        getattr(getattr(user, relation, None), "department_id", None) == int(department_id)
        for relation in ("studentprofile", "externalstudentprofile", "facultyprofile")
    )


def csv_content(report_type, rows):
    if not rows:
        return ""
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0].keys()), extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        safe_row = {}
        for key, value in row.items():
            text = str(value) if value is not None else ""
            safe_row[key] = "'" + text if text.startswith(("=", "+", "-", "@")) else text
        writer.writerow(safe_row)
    return output.getvalue()

