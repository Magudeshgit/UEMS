from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from audit.services import record as audit_record

from identity.models import CustomUser
from identity.notifications import notify
from participate.models import Registration, RegistrationMember
from provision.models import RegistrationConfiguration, RegistrationScopeMap


@dataclass(frozen=True)
class EligibilityResult:
    allowed: bool
    reason: str


def _profile_scope(user):
    try:
        profile = user.studentprofile
        return "MCET Student", profile.department_id, profile.year_of_study_id
    except CustomUser.studentprofile.RelatedObjectDoesNotExist:
        pass
    try:
        profile = user.externalstudentprofile
        return "External Student", profile.department_id, profile.year_of_study_id
    except CustomUser.externalstudentprofile.RelatedObjectDoesNotExist:
        pass
    try:
        profile = user.facultyprofile
        return "Faculty", profile.department_id, None
    except CustomUser.facultyprofile.RelatedObjectDoesNotExist:
        return None


def _support_file_check(user, round_obj):
    from participate.models import SupportFileAcknowledgement
    from provision.models import SupportFileEventConfiguration
    requirements = SupportFileEventConfiguration.objects.filter(
        round=round_obj, restrict_registration_until_download=True,
    )
    missing = requirements.exclude(
        acknowledgements__user=user, acknowledgements__acknowledged=True,
    ).exists()
    if missing:
        return EligibilityResult(False, "Download and acknowledge the required support files before registering.")
    return None


def eligibility(user_or_email, round_obj, *, check_support=True):
    if isinstance(user_or_email, str):
        user = CustomUser.objects.filter(email__iexact=user_or_email.strip()).first()
        if user is None:
            return EligibilityResult(False, "Create an account before registering.")
    else:
        user = user_or_email

    try:
        config = round_obj.registrationconfiguration
    except RegistrationConfiguration.DoesNotExist:
        return EligibilityResult(False, "Registration is not set up for this round.")

    if round_obj.round_generic == "PROGRESSIVE" and round_obj.previous_round_id:
        from orchestrate.models import ProgressionState
        from provision.models import EventRound
        previous = EventRound.objects.get(pk=round_obj.previous_round_id)
        if previous.results_published_at is None:
            return EligibilityResult(False, "The previous round's results have not been published yet.")
        qualified = ProgressionState.objects.filter(
            round=previous,
            status=ProgressionState.status_choices[0][0],
            registration__round=previous,
        ).filter(
            Q(registration__registrar=user) | Q(registration__members__user=user),
        ).exists()
        if not qualified:
            return EligibilityResult(False, "Only participants qualified in the previous round can register here.")

    now = timezone.now()
    if config.registration_start >= config.registration_end:
        return EligibilityResult(False, "Registration is not set up for this round.")
    if now < config.registration_start:
        return EligibilityResult(False, "Registration has not opened yet.")
    if now >= config.registration_end:
        return EligibilityResult(False, "Registration is closed.")

    profile_scope = _profile_scope(user)
    if profile_scope is None:
        return EligibilityResult(False, "Your account profile is not eligible to register.")
    scope_type, department_id, year_id = profile_scope
    enabled = {
        "MCET Student": config.allow_internal_registration,
        "External Student": config.allow_external_registration,
        "Faculty": config.allow_faculty_registration,
    }[scope_type]
    if not enabled:
        return EligibilityResult(False, "Registration is not open to your account type.")

    cohorts = config.only_cohort_registration.all()
    if cohorts.exists():
        if not cohorts.filter(members=user).exists():
            return EligibilityResult(False, "You are not a member of an eligible cohort.")
    else:
        scopes = RegistrationScopeMap.objects.filter(registration_config=config, scope_type=scope_type)
        if scopes.exists() and not scopes.filter(department_id=department_id).filter(
            year_of_study_id__isnull=True
        ).exists() and not scopes.filter(department_id=department_id, year_of_study_id=year_id).exists():
            return EligibilityResult(False, "Your department and year are not eligible for this round.")

    if Registration.objects.filter(round=round_obj, registrar=user).exists() or RegistrationMember.objects.filter(
        round=round_obj, user=user
    ).exists():
        return EligibilityResult(False, "You are already registered for this round.")

    if check_support:
        support_result = _support_file_check(user, round_obj)
        if support_result:
            return support_result
    return EligibilityResult(True, "Eligible to register.")


@dataclass(frozen=True)
class RegistrationResult:
    allowed: bool
    reason: str
    registration: Registration | None = None


@transaction.atomic
def register_individual(user, round_id):
    from django.conf import settings
    from django.urls import reverse
    from provision.models import EventRound

    round_obj = EventRound.objects.select_related("track__event").get(pk=round_id)
    result = eligibility(user, round_obj)
    if not result.allowed:
        return RegistrationResult(False, result.reason)
    config = RegistrationConfiguration.objects.get(round=round_obj)
    if config.team_configuration_id:
        return RegistrationResult(False, "This round requires a team registration.")
    if config.max_participants is not None and Registration.objects.filter(round=round_obj).count() >= config.max_participants:
        return RegistrationResult(False, "This round has reached its registration capacity.")
    try:
        with transaction.atomic():
            registration = Registration.objects.create(round=round_obj, registrar=user)
            RegistrationMember.objects.create(registration=registration, round=round_obj, user=user)
            audit_record(user, "registration.create", registration)
    except IntegrityError:
        return RegistrationResult(False, "You are already registered for this round.")
    event = round_obj.track.event
    notify(
        user,
        "identity/email/registration_notice.html",
        {
            "subject": f"Registration confirmed: {event.event_name}",
            "heading": "Your registration is confirmed",
            "body": f"You are registered for {round_obj.round_name} at {event.event_name}.",
            "link": f"{settings.BASE_URL}{reverse('participant_dashboard')}",
        },
        f"registration:{registration.pk}:confirmed",
    )
    return RegistrationResult(True, "Registration confirmed.", registration)


@transaction.atomic
def cancel_registration(user, registration):
    registration = Registration.objects.select_for_update().select_related(
        "round", "team__team_lead",
    ).filter(pk=registration.pk).first()
    if registration is None:
        return RegistrationResult(False, "Registration not found.")
    if registration.team_id:
        if registration.team.team_lead_id != user.pk:
            return RegistrationResult(False, "Only the team leader can cancel this registration.")
    elif registration.registrar_id != user.pk:
        return RegistrationResult(False, "You cannot cancel another user's registration.")
    try:
        config = RegistrationConfiguration.objects.get(round=registration.round)
    except RegistrationConfiguration.DoesNotExist:
        return RegistrationResult(False, "Registration is not configured for this round.")
    if timezone.now() >= config.registration_end:
        return RegistrationResult(False, "Registration can only be cancelled before the registration window closes.")
    team = registration.team
    member_maps = list(team.member_map.all()) if team else []
    audit_record(user, "registration.cancel", registration)
    registration.delete()
    if team:
        team.delete()
        for member_map in member_maps:
            member_map.delete()
    return RegistrationResult(True, "Registration cancelled; the seat is available again.")
