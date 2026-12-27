from django.core.exceptions import ValidationError

from audit.models import AuditEntry

_SENSITIVE_KEYS = {"password", "token", "signed_url", "secret", "authorization"}


def record(actor, action, obj, *, event=None, data=None, system=False):
    if actor is None and not system:
        raise ValidationError("An authenticated actor is required for audit records.")
    if actor is not None and not getattr(actor, "is_authenticated", False):
        raise ValidationError("An authenticated actor is required for audit records.")
    if not action or len(action) > 100:
        raise ValidationError("Audit action is invalid.")
    event = event or _event_for(obj)
    if event is None or not getattr(obj, "pk", None):
        raise ValidationError("Audit records need a saved object and event.")
    safe_data = {
        str(key): value for key, value in (data or {}).items()
        if str(key).casefold() not in _SENSITIVE_KEYS
    }
    return AuditEntry.objects.create(
        actor=actor,
        action=action,
        object_type=obj._meta.label_lower,
        object_id=str(obj.pk),
        event=event,
        data=safe_data,
    )


def _event_for(obj):
    if obj._meta.label_lower == "provision.event":
        return obj
    event = getattr(obj, "event", None)
    if event is not None:
        return event
    round_obj = getattr(obj, "round", None)
    if round_obj is not None:
        return round_obj.track.event
    track = getattr(obj, "track", None)
    if track is not None:
        return track.event
    registration = getattr(obj, "registration", None)
    if registration is not None:
        return registration.round.track.event
    return None
