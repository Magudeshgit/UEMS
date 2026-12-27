from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from participate.models import AttendanceLog, RegistrationMember
from provision.models import AttendanceConfiguration


def _config_and_member(config_id, round_id, user_id):
    config = AttendanceConfiguration.objects.select_related("round").filter(pk=config_id, round_id=round_id).first()
    if config is None:
        raise ValidationError("Attendance is not configured for this round.")
    membership = RegistrationMember.objects.select_related("registration").filter(
        round_id=config.round_id, user_id=user_id,
    ).first()
    if membership is None:
        raise ValidationError("Only confirmed round members can have attendance marked.")
    return config, membership


def _check_window(config, at):
    if not config.manual_override and not (config.attendance_window_start <= at <= config.attendance_window_close):
        raise ValidationError("Attendance is outside the configured window.")


@transaction.atomic
def check_in(config_id, round_id, user_id, *, at=None):
    config, membership = _config_and_member(config_id, round_id, user_id)
    at = at or timezone.now()
    _check_window(config, at)
    try:
        return AttendanceLog.objects.create(
            attendance_configuration=config, registration=membership.registration,
            user_id=user_id, check_in=at,
        )
    except IntegrityError as exc:
        raise ValidationError("Attendance has already been checked in.") from exc


@transaction.atomic
def check_out(config_id, round_id, user_id, *, at=None):
    config, _membership = _config_and_member(config_id, round_id, user_id)
    at = at or timezone.now()
    _check_window(config, at)
    log = AttendanceLog.objects.select_for_update().filter(
        attendance_configuration=config, user_id=user_id,
    ).first()
    if log is None:
        raise ValidationError("Check-in must be recorded before check-out.")
    if log.check_out is not None:
        raise ValidationError("Attendance has already been checked out.")
    if at <= log.check_in:
        raise ValidationError("Check-out must be after check-in.")
    log.check_out = at
    log.save(update_fields=["check_out"])
    return log


def search_members(config, query=""):
    members = RegistrationMember.objects.filter(round=config.round).select_related(
        "user", "registration",
    ).order_by("user__last_name", "user__first_name", "user__email")
    query = query.strip()
    if query:
        members = members.filter(
            user__first_name__icontains=query,
        ) | members.filter(user__last_name__icontains=query) | members.filter(user__email__icontains=query)
        members = members | RegistrationMember.objects.filter(round=config.round).filter(
            Q(user__studentprofile__register_number__icontains=query)
            | Q(user__externalstudentprofile__register_number__icontains=query)
        ).select_related("user", "registration")
        members = members.distinct()
    return members\n