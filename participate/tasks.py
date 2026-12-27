from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from audit.services import record as audit_record
from identity.notifications import notify
from participate.models import RegistrationInvite, RegistrationRequest
from participate.services.team_registration import NOTICE_TEMPLATE, _local_time


@shared_task
def expire_registration_requests():
    now = timezone.now()
    pending = RegistrationRequest.objects.select_related("round").filter(
        status=RegistrationRequest.Status.PENDING,
        round__registrationconfiguration__registration_end__lte=now,
    )
    expired = 0
    for request_obj in pending.iterator():
        changed = RegistrationRequest.objects.filter(
            pk=request_obj.pk, status=RegistrationRequest.Status.PENDING,
        ).update(status=RegistrationRequest.Status.EXPIRED, updated_at=now)
        if not changed:
            continue
        audit_record(None, "registration_request.expire", request_obj, system=True, data={"reason": "scheduled_registration_close"})
        RegistrationInvite.objects.filter(
            request=request_obj, status=RegistrationInvite.Status.INVITED,
        ).update(status=RegistrationInvite.Status.REVOKED, updated_at=now)
        close_at = _local_time(request_obj.round.registrationconfiguration.registration_end)
        notify(request_obj.leader, NOTICE_TEMPLATE, {
            "kind": "team_request_expired", "subject": f"Team request expired: {request_obj.team_name}",
            "heading": "Team request expired",
            "body": f"Registration closed at {close_at}. Your pending team request expired without reserving a seat.",
        }, f"team-request:{request_obj.pk}:expired")
        expired += 1
    return expired


@shared_task
def remind_registration_closing():
    now = timezone.now()
    cutoff = now + timedelta(hours=24)
    pending = RegistrationRequest.objects.select_related("leader", "round__registrationconfiguration").filter(
        status=RegistrationRequest.Status.PENDING,
        round__registrationconfiguration__registration_end__gt=now,
        round__registrationconfiguration__registration_end__lte=cutoff,
    )
    created = 0
    for request_obj in pending.iterator():
        dedupe_key = f"team-request:{request_obj.pk}:closing-24h"
        if not request_obj.leader.notifications.filter(dedupe_key=dedupe_key).exists():
            created += 1
        end_at = _local_time(request_obj.round.registrationconfiguration.registration_end)
        notify(request_obj.leader, NOTICE_TEMPLATE, {
            "kind": "team_request_closing", "subject": f"Registration closes soon: {request_obj.team_name}",
            "heading": "Registration closes within 24 hours",
            "body": f"Registration for {request_obj.round.round_name} closes at {end_at}. Your team request does not reserve a seat.",
        }, dedupe_key)
    return created
