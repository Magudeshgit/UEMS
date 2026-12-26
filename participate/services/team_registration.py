from dataclasses import dataclass
from datetime import timedelta

from django.core import signing
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from participate.models import RegistrationInvite, RegistrationRequest
from participate.services.registration import eligibility
from provision.models import RegistrationConfiguration

INVITE_SALT = "participate.registration-invite.v1"
INVITE_MAX_AGE = timedelta(days=7)


@dataclass(frozen=True)
class TeamRequestResult:
    allowed: bool
    reason: str
    request: RegistrationRequest | None = None


def _open_window(request_obj, now=None):
    now = now or timezone.now()
    config = RegistrationConfiguration.objects.get(round=request_obj.round)
    return config.registration_start <= now < config.registration_end


@transaction.atomic
def create_team_request(leader, round_obj, team_name, member_emails):
    result = eligibility(leader, round_obj)
    if not result.allowed:
        return TeamRequestResult(False, result.reason)
    try:
        config = RegistrationConfiguration.objects.select_related("team_configuration").get(round=round_obj)
    except RegistrationConfiguration.DoesNotExist:
        return TeamRequestResult(False, "Registration is not set up for this round.")
    team_config = config.team_configuration
    if team_config is None or team_config.event_id != round_obj.track.event_id:
        return TeamRequestResult(False, "Team registration is not configured for this round.")
    name = (team_name or "").strip()
    emails = [email.strip().casefold() for email in member_emails if email and email.strip()]
    if not name:
        return TeamRequestResult(False, "Enter a team name.")
    if len(emails) != len(set(emails)) or leader.email.casefold() in emails:
        return TeamRequestResult(False, "Invite emails must be unique and cannot be the leader's email.")
    try:
        for email in emails:
            validate_email(email)
    except ValidationError:
        return TeamRequestResult(False, "Enter valid teammate email addresses.")
    total_size = len(emails) + 1
    if not team_config.min_team_size <= total_size <= team_config.max_team_size:
        return TeamRequestResult(False, "The team size is outside the configured limits.")
    if not emails:
        return TeamRequestResult(False, "Add at least one teammate.")
    request_obj = RegistrationRequest.objects.create(
        round=round_obj, leader=leader, team_name=name,
    )
    RegistrationInvite.objects.bulk_create([
        RegistrationInvite(request=request_obj, email=email) for email in emails
    ])
    return TeamRequestResult(True, "Team request submitted. It does not reserve a seat.", request_obj)


def invite_token(invite):
    return signing.dumps({
        "invite_id": invite.pk, "email": invite.email,
        "version": invite.updated_at.isoformat(),
    }, salt=INVITE_SALT)


def resolve_invite(token, user):
    try:
        payload = signing.loads(token, salt=INVITE_SALT, max_age=INVITE_MAX_AGE)
        invite = RegistrationInvite.objects.select_related("request__round").get(
            pk=payload["invite_id"], email=payload["email"],
        )
    except (signing.BadSignature, KeyError, RegistrationInvite.DoesNotExist) as exc:
        raise ValueError("This invitation is invalid or expired.") from exc
    if payload.get("version") != invite.updated_at.isoformat():
        raise ValueError("This invitation has been replaced or revoked.")
    if not user.is_authenticated or not user.verified or user.email.casefold() != invite.email.casefold():
        raise PermissionError("Sign in with the verified email address that received this invitation.")
    if invite.status != RegistrationInvite.Status.INVITED or invite.request.status != RegistrationRequest.Status.PENDING:
        raise ValueError("This invitation is no longer active.")
    return invite


@transaction.atomic
def cancel_team_request(leader, request_id):
    request_obj = RegistrationRequest.objects.select_related("round").filter(pk=request_id, leader=leader).first()
    if request_obj is None:
        return TeamRequestResult(False, "Team request not found.")
    if request_obj.status != RegistrationRequest.Status.PENDING or not _open_window(request_obj):
        return TeamRequestResult(False, "This pending request cannot be cancelled now.")
    request_obj.status = RegistrationRequest.Status.CANCELLED
    request_obj.save(update_fields=["status", "updated_at"])
    request_obj.invites.filter(status=RegistrationInvite.Status.INVITED).update(status=RegistrationInvite.Status.REVOKED)
    return TeamRequestResult(True, "Team request cancelled.", request_obj)


@transaction.atomic
def change_invite(leader, request_id, invite_id, *, revoke):
    invite = RegistrationInvite.objects.select_related("request__round").filter(
        pk=invite_id, request_id=request_id, request__leader=leader,
    ).first()
    if invite is None:
        return TeamRequestResult(False, "Invitation not found.")
    if invite.request.status != RegistrationRequest.Status.PENDING or not _open_window(invite.request):
        return TeamRequestResult(False, "This invitation cannot be changed now.")
    if revoke:
        invite.status = RegistrationInvite.Status.REVOKED
        invite.user = None
    elif invite.status == RegistrationInvite.Status.REVOKED:
        invite.status = RegistrationInvite.Status.INVITED
        invite.user = None
    else:
        return TeamRequestResult(False, "This invitation cannot be replaced now.")
    invite.save(update_fields=["status", "user", "updated_at"])
    return TeamRequestResult(True, "Invitation updated.", invite.request)
