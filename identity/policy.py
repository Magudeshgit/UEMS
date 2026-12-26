"""Central exact-match authorization policy for organizer permissions."""
from django.apps import apps
from django.contrib.contenttypes.models import ContentType

from identity.models import AccessControl
from provision.models import Event, EventRound, EventTrack

# Public permission codes stored in AccessControl. Unknown codes fail closed.
PERMISSION_CODES = frozenset({
    "create_event", "read_event", "read_event_config", "update_event_config", "delete_event_config",
    "create_tracks", "read_track_config", "update_track_config", "delete_track_config",
    "create_rounds", "read_round_config", "update_round_config", "delete_round_config",
    "read_track", "read_round",
    "create_registration_config", "read_registration_config", "update_registration_config", "delete_registration_config",
    "create_jury_panel", "read_jury_panel", "update_jury_panel", "delete_jury_panel",
    "create_file_submission", "read_file_submission", "update_file_submission", "delete_file_submission",
    "create_support_file_config", "read_support_file_config", "update_support_file_config", "delete_support_file_config",
    "create_attendance_configuration", "read_attendance_configuration", "update_attendance_configuration", "delete_attendance_configuration",
    "create_team_configuration", "read_team_configuration", "update_team_configuration", "delete_team_configuration",
    "create_cohort_config", "read_cohort_config", "update_cohort_config", "delete_cohort_config",
    "read_event_report", "read_attendance_report", "read_evaluation_report", "read_file_submission_report",
    "download_event_report", "download_attendance_report", "download_evaluation_report", "download_file_submission_report",
})

MODULE_MODELS = {
    "registration_config": "registrationconfiguration",
    "jury_panel": "jurypanelconfiguration",
    "file_submission": "filesubmissionmanager",
    "support_file_config": "supportfileeventconfiguration",
    "attendance_configuration": "attendanceconfiguration",
    "team_configuration": "teamconfiguration",
    "cohort_config": "cohort",
}

EVENT_SCOPED_MODULE_SUFFIXES = frozenset({"team_configuration", "cohort_config"})
ROUND_SCOPED_MODULE_SUFFIXES = frozenset({
    "registration_config",
    "jury_panel",
    "file_submission",
    "support_file_config",
    "attendance_configuration",
})

ROUND_SCOPED_MODULE_MODELS = frozenset({
    *(MODULE_MODELS[s] for s in ROUND_SCOPED_MODULE_SUFFIXES),
})
ROUND_SCOPED_MODELS = frozenset({
    "eventround",
    *ROUND_SCOPED_MODULE_MODELS,
})
EVENT_SCOPED_MODULE_MODELS = frozenset({
    *(MODULE_MODELS[s] for s in EVENT_SCOPED_MODULE_SUFFIXES),
})


def permission_suffix(code):
    for prefix in ("create_", "read_", "update_", "delete_", "download_"):
        if code.startswith(prefix):
            return code[len(prefix):]
    return code


def expected_model_for_code(code):
    """Return the exact ContentType.model name expected for a permission code."""
    if code not in PERMISSION_CODES:
        return None
    if code in {"create_event", "read_event", "read_event_config", "update_event_config", "delete_event_config", "create_tracks"}:
        return "event"
    if code in {"read_track", "read_track_config", "update_track_config", "delete_track_config", "create_rounds"}:
        return "eventtrack"
    if code in {"read_round", "read_round_config", "update_round_config", "delete_round_config"}:
        return "eventround"
    if code.endswith("_report"):
        return "eventround"
    return MODULE_MODELS.get(permission_suffix(code))


def _model_class_for_name(model_name):
    return next((model for model in apps.get_models() if model._meta.model_name == model_name), None)


def _event_instance(event):
    if isinstance(event, Event):
        return event
    return Event.objects.filter(pk=event).first()


def _object_scope(obj, event):
    """Return the ACL target object and content-type model class, rejecting cross-event objects."""
    if obj is None:
        return event, event
    if isinstance(obj, Event):
        return (obj, obj) if obj.pk == event.pk else (None, None)
    if isinstance(obj, EventTrack):
        return (obj, obj) if obj.event_id == event.pk else (None, None)
    if isinstance(obj, EventRound):
        return (obj, obj) if obj.track.event_id == event.pk else (None, None)
    if obj._meta.model_name in EVENT_SCOPED_MODULE_MODELS:
        # TeamConfiguration has event_id; Cohort is a user-library object scoped to event at check time.
        if hasattr(obj, "event_id") and obj.event_id != event.pk:
            return None, None
        return event, obj.__class__
    if getattr(obj, "round_id", None):
        if obj.round.track.event_id != event.pk:
            return None, None
        return obj.round, obj.round
    if getattr(obj, "event_id", None):
        if obj.event_id != event.pk:
            return None, None
        return obj, obj
    return None, None


def can(user, code, event, obj=None):
    """Check one exact permission code, scoped to an event and optional object."""
    if code not in PERMISSION_CODES or not getattr(user, "is_authenticated", False):
        return False
    event = _event_instance(event)
    if event is None:
        return False
    target, typed_object = _object_scope(obj, event)
    if target is None:
        return False
    if code.startswith(("create_", "update_", "delete_")) and event.active_state() == "Completed":
        return False
    if event.creator_id == user.pk:
        return True
    suffix = permission_suffix(code)
    module_model = MODULE_MODELS.get(suffix)
    if module_model:
        model_cls = _model_class_for_name(module_model)
        if model_cls is None:
            return False
        if suffix in EVENT_SCOPED_MODULE_SUFFIXES:
            target = event
        elif isinstance(obj, EventRound):
            target = obj
        elif obj is not None and getattr(obj, "round_id", None):
            target = obj.round
        else:
            return False
        typed_object = model_cls
    if target is None:
        return False
    content_type = ContentType.objects.get_for_model(typed_object)
    return AccessControl.objects.filter(
        user=user,
        event=event,
        content_type=content_type,
        object_id=target.pk,
        code_name=code,
    ).exists()
