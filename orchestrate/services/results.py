from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from audit.services import record as audit_record

from identity.notifications import notify
from orchestrate.models import ProgressionState, ResultPublicationAudit
from participate.models import Registration, RegistrationMember
from provision.models import EventRound


def _creator_only(actor, round_obj):
    if not getattr(actor, "is_authenticated", False) or round_obj.track.event.creator_id != actor.pk:
        raise PermissionDenied("Only the event creator can publish or change round results.")


@transaction.atomic
def set_progression(actor, registration, round_obj, status, attested_member):
    round_obj = EventRound.objects.select_related("track__event").get(pk=round_obj.pk)
    _creator_only(actor, round_obj)
    if round_obj.results_published_at is not None:
        raise ValidationError("Unpublish results before changing an outcome.")
    if status not in {ProgressionState.status_choices[0][0], ProgressionState.status_choices[1][0]}:
        raise ValidationError("Result status must be Qualified or Eliminated.")
    registration = Registration.objects.filter(pk=registration.pk, round=round_obj).first()
    if registration is None:
        raise PermissionDenied("Registration does not belong to this round.")
    member = RegistrationMember.objects.filter(
        registration=registration, round=round_obj, user_id=getattr(attested_member, "pk", attested_member),
    ).select_related("user").first()
    if member is not None:
        attested_user = member.user
    elif not registration.members.exists() and registration.registrar_id == getattr(attested_member, "pk", attested_member):
        attested_user = registration.registrar
    else:
        raise PermissionDenied("Attested member must belong to this registration.")
    state, _ = ProgressionState.objects.update_or_create(
        registration=registration, round=round_obj,
        defaults={"status": status, "attested_member": attested_user},
    )
    audit_record(actor, "advancement.set", state, data={"status": status})
    return state


@transaction.atomic
def apply_top_n(actor, round_obj, count, attested_members, *, rankings=None):
    _creator_only(actor, round_obj)
    if round_obj.results_published_at is not None:
        raise ValidationError("Unpublish results before changing outcomes.")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValidationError("Top-N must be a positive whole number.")
    if not isinstance(attested_members, dict):
        raise ValidationError("Choose an attested participant for every registration.")
    if rankings is None:
        from orchestrate.services.evaluations import round_rankings
        rankings = round_rankings(round_obj)
    result = []
    for row in rankings:
        registration = row["registration"]
        attested_member_id = attested_members.get(registration.pk, attested_members.get(str(registration.pk)))
        status = "QUALIFIED" if row.get("rank") is not None and row["rank"] <= count else "ELIMINATED"
        result.append(set_progression(actor, registration, round_obj, status, attested_member_id))
    return result


@transaction.atomic
def publish_results(actor, round_obj):
    round_obj = EventRound.objects.select_for_update().select_related("track__event").get(pk=round_obj.pk)
    _creator_only(actor, round_obj)
    undecided = Registration.objects.filter(round=round_obj).exclude(
        progression_states__round=round_obj,
    ).exists()
    if undecided:
        raise ValidationError("Every confirmed registration needs a result before publishing.")
    if round_obj.results_published_at is not None:
        return round_obj
    round_obj.results_published_at = timezone.now()
    round_obj.save(update_fields=["results_published_at"])
    ResultPublicationAudit.objects.create(
        round=round_obj, actor=actor, action=ResultPublicationAudit.Action.PUBLISHED,
    )
    audit_record(actor, "results.publish", round_obj)
    registrations = Registration.objects.filter(round=round_obj).prefetch_related("members__user", "registrar")
    for registration in registrations:
        members = list(registration.members.all())
        users = [member.user for member in members] or [registration.registrar]
        state = registration.progression_states.get(round=round_obj)
        for user in users:
            if user is None:
                continue
            notify(
                user,
                "orchestrate/email/results_published.html",
                {
                    "subject": f"Round results published: {round_obj.round_name}",
                    "text": f"Results for {round_obj.round_name} are now available in your participation dashboard.",
                    "event_name": round_obj.track.event.event_name,
                    "round_name": round_obj.round_name,
                    "status": state.status,
                },
                dedupe_key=f"round-results:{round_obj.pk}:{round_obj.results_published_at.isoformat()}:{registration.pk}:{user.pk}",
            )
    return round_obj


@transaction.atomic
def unpublish_results(actor, round_obj):
    round_obj = EventRound.objects.select_for_update().select_related("track__event").get(pk=round_obj.pk)
    _creator_only(actor, round_obj)
    if round_obj.results_published_at is None:
        return round_obj
    round_obj.results_published_at = None
    round_obj.save(update_fields=["results_published_at"])
    ResultPublicationAudit.objects.create(
        round=round_obj, actor=actor, action=ResultPublicationAudit.Action.UNPUBLISHED,
    )
    audit_record(actor, "results.unpublish", round_obj)
    return round_obj
