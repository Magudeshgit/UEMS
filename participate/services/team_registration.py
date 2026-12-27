from dataclasses import dataclass
from datetime import timedelta

from django.core import signing
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from audit.services import record as audit_record

from identity.notifications import notify
from participate.models import MemberMap, Registration, RegistrationInvite, RegistrationMember, RegistrationRequest, Team
from participate.services.registration import eligibility
from provision.models import RegistrationConfiguration

INVITE_SALT = "participate.registration-invite.v1"
INVITE_MAX_AGE = timedelta(days=7)
NOTICE_TEMPLATE = "identity/email/registration_notice.html"


def _send_notice(recipient, *, kind, dedupe_key, subject, heading, body, link=""):
    return notify(recipient, NOTICE_TEMPLATE, {
        "kind": kind, "subject": subject, "heading": heading, "body": body, "link": link,
    }, dedupe_key)


@dataclass(frozen=True)
class TeamRequestResult:
    allowed: bool
    reason: str
    request: RegistrationRequest | None = None


@dataclass(frozen=True)
class InviteResponseResult:
    allowed: bool
    reason: str
    request: RegistrationRequest | None = None
    converted: bool = False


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
    audit_record(leader, "registration_request.create", request_obj, data={"invite_count": len(emails)})
    _send_notice(
        leader, kind="team_request_submitted", dedupe_key=f"team-request:{request_obj.pk}:submitted",
        subject=f"Team request submitted: {name}", heading="Team request submitted",
        body=f"Your team request for {round_obj.round_name} is pending. It does not reserve a registration seat.",
    )
    for invite in request_obj.invites.all():
        link = f"{settings.BASE_URL}{reverse('respond_registration_invite', kwargs={'token': invite_token(invite)})}"
        _send_notice(
            invite.email, kind="team_invite", dedupe_key=f"team-invite:{invite.pk}:{invite.updated_at.isoformat()}",
            subject=f"Invitation to join {name}", heading=f"Join {name}",
            body=f"{leader.get_full_name()} invited you to join {round_obj.round_name}. Sign in with this verified email to accept.",
            link=link,
        )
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
    audit_record(leader, "registration_request.cancel", request_obj)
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
    if not revoke:
        link = f"{settings.BASE_URL}{reverse('respond_registration_invite', kwargs={'token': invite_token(invite)})}"
        _send_notice(
            invite.email, kind="team_invite", dedupe_key=f"team-invite:{invite.pk}:{invite.updated_at.isoformat()}",
            subject=f"Invitation to join {invite.request.team_name}", heading=f"Join {invite.request.team_name}",
            body=f"You have a new invitation to join {invite.request.round.round_name}.", link=link,
        )
    return TeamRequestResult(True, "Invitation updated.", invite.request)


def _local_time(value):
    return timezone.localtime(value).strftime("%b %d, %Y at %I:%M %p %Z")


@transaction.atomic
def respond_to_invite(token, user, *, accept):
    try:
        invite = resolve_invite(token, user)
    except (PermissionError, ValueError) as exc:
        return InviteResponseResult(False, str(exc))
    request_obj = RegistrationRequest.objects.select_for_update().select_related("round__track__event", "leader").get(
        pk=invite.request_id,
    )
    invite = RegistrationInvite.objects.select_for_update().get(pk=invite.pk)
    if not accept:
        invite.status = RegistrationInvite.Status.DECLINED
        invite.user = user
        invite.save(update_fields=["status", "user", "updated_at"])
        audit_record(user, "registration_invite.decline", request_obj, data={"invite_id": invite.pk})
        _send_notice(
            request_obj.leader, kind="team_invite_declined",
            dedupe_key=f"team-request:{request_obj.pk}:invite:{invite.pk}:declined",
            subject=f"An invite was declined: {request_obj.team_name}", heading="An invite was declined",
            body=f"{user.email} declined the invitation. Replace or revoke that invite before the team can be confirmed.",
        )
        return InviteResponseResult(True, "Invitation declined. The leader must replace or revoke it before confirmation.", request_obj)

    config = RegistrationConfiguration.objects.get(round=request_obj.round)
    now = timezone.now()
    if now >= config.registration_end:
        request_obj.status = RegistrationRequest.Status.EXPIRED
        request_obj.save(update_fields=["status", "updated_at"])
        audit_record(user, "registration_request.expire", request_obj, data={"reason": "registration_closed"})
        return InviteResponseResult(
            False, f"Registration closed at {_local_time(config.registration_end)}. The pending team request expired.", request_obj,
        )
    if now < config.registration_start:
        return InviteResponseResult(False, "Registration has not opened yet.", request_obj)

    result = eligibility(user, request_obj.round, check_support=False)
    if not result.allowed:
        return InviteResponseResult(False, result.reason, request_obj)
    invite.status = RegistrationInvite.Status.ACCEPTED
    invite.user = user
    invite.save(update_fields=["status", "user", "updated_at"])
    audit_record(user, "registration_invite.accept", request_obj, data={"invite_id": invite.pk})
    _send_notice(
        request_obj.leader, kind="team_invite_accepted",
        dedupe_key=f"team-request:{request_obj.pk}:invite:{invite.pk}:accepted",
        subject=f"An invite was accepted: {request_obj.team_name}", heading="An invite was accepted",
        body=f"{user.email} accepted the invitation. The team request is not confirmed until every active invite accepts.",
    )

    active_invites = request_obj.invites.exclude(status=RegistrationInvite.Status.REVOKED)
    if active_invites.exclude(status=RegistrationInvite.Status.ACCEPTED).exists():
        return InviteResponseResult(True, "Acceptance recorded. The request is pending other invitees.", request_obj)

    if now < config.registration_start or now >= config.registration_end:
        request_obj.status = RegistrationRequest.Status.EXPIRED
        request_obj.save(update_fields=["status", "updated_at"])
        audit_record(user, "registration_request.expire", request_obj, data={"reason": "registration_closed"})
        _send_notice(
            request_obj.leader, kind="team_request_expired",
            dedupe_key=f"team-request:{request_obj.pk}:expired",
            subject=f"Team request expired: {request_obj.team_name}", heading="Team request expired",
            body=f"Registration closed at {_local_time(config.registration_end)}. Your pending team request expired without reserving a seat.",
        )
        return InviteResponseResult(
            False, f"Registration closed at {_local_time(config.registration_end)}. The pending team request expired.", request_obj,
        )

    member_users = [request_obj.leader] + [entry.user for entry in active_invites.select_related("user")]
    if not config.team_configuration.min_team_size <= len(member_users) <= config.team_configuration.max_team_size:
        return InviteResponseResult(False, "The accepted team no longer meets the configured team size.", request_obj)
    for member in member_users:
        member_eligibility = eligibility(member, request_obj.round, check_support=False)
        if not member_eligibility.allowed:
            return InviteResponseResult(False, member_eligibility.reason, request_obj)

    if config.max_participants is not None and Registration.objects.filter(round=request_obj.round).count() >= config.max_participants:
        request_obj.status = RegistrationRequest.Status.CANCELLED
        request_obj.save(update_fields=["status", "updated_at"])
        audit_record(user, "registration_request.capacity_cancel", request_obj)
        _send_notice(
            request_obj.leader, kind="team_request_full",
            dedupe_key=f"team-request:{request_obj.pk}:full",
            subject=f"Team request cancelled: {request_obj.team_name}", heading="Registration capacity was reached",
            body=f"Registration capacity was reached before {_local_time(config.registration_end)}. Your team request was cancelled and no seat was reserved.",
        )
        active_invites.filter(status=RegistrationInvite.Status.INVITED).update(status=RegistrationInvite.Status.REVOKED)
        return InviteResponseResult(
            False, f"Registration capacity was reached before {_local_time(config.registration_end)}. The team request was cancelled; no seat was reserved.",
            request_obj,
        )

    try:
        with transaction.atomic():
            team = Team.objects.create(team_name=request_obj.team_name, team_lead=request_obj.leader, creator=request_obj.leader)
            for member in member_users:
                role = "Leader" if member.pk == request_obj.leader_id else "Member"
                member_map = MemberMap.objects.create(role_name=role, member=member, consented=True)
                team.member_map.add(member_map)
            registration = Registration.objects.create(round=request_obj.round, registrar=request_obj.leader, team=team)
            RegistrationMember.objects.bulk_create([
                RegistrationMember(registration=registration, round=request_obj.round, user=member)
                for member in member_users
            ])
    except IntegrityError:
        invite.status = RegistrationInvite.Status.DECLINED
        invite.save(update_fields=["status", "updated_at"])
        return InviteResponseResult(False, "A team member has already registered for this round.", request_obj)

    request_obj.status = RegistrationRequest.Status.CONVERTED
    request_obj.registration = registration
    request_obj.save(update_fields=["status", "registration", "updated_at"])
    audit_record(request_obj.leader, "registration.team_create", registration)
    _send_notice(
        request_obj.leader, kind="team_registration", dedupe_key=f"team-request:{request_obj.pk}:confirmed:leader",
        subject=f"Team registered: {request_obj.team_name}", heading="Your team is registered",
        body=f"Your team registration for {request_obj.round.round_name} is confirmed.",
    )
    for member in member_users[1:]:
        _send_notice(
            member, kind="team_registration", dedupe_key=f"team-request:{request_obj.pk}:confirmed:{member.pk}",
            subject=f"Team registered: {request_obj.team_name}", heading="Your team is registered",
            body=f"Your registration with {request_obj.team_name} for {request_obj.round.round_name} is confirmed.",
        )
    RegistrationInvite.objects.filter(
        request__round=request_obj.round, email__iexact=user.email,
        status=RegistrationInvite.Status.INVITED,
    ).exclude(request=request_obj).update(status=RegistrationInvite.Status.DECLINED, user=user)
    return InviteResponseResult(True, "Team registration confirmed.", request_obj, converted=True)
