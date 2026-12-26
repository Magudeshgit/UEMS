"""Central exact-match authorization policy for organizer permissions."""
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q

from identity.models import AccessControl
from provision.models import Event, EventRound, EventTrack

# Public permission codes stored in AccessControl. Unknown codes fail closed.
PERMISSION_CODES = frozenset({
    "create_event", "read_event", "read_event_config", "update_event_config", "delete_event_config",
    "create_tracks", "read_track_config", "update_track_config", "delete_track_config",
    "create_rounds", "create_track_config", "read_round_config", "update_round_config", "delete_round_config",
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


def _event_instance(event):
    if isinstance(event, Event):
        return event
    return Event.objects.filter(pk=event).first()


def _object_scope(obj, event):
    """Return the ACL object and content type target, rejecting cross-event objects."""
    if obj is None:
        return event, event
    if isinstance(obj, Event):
        return (obj, obj) if obj.pk == event.pk else (None, None)
    if isinstance(obj, EventTrack):
        return (obj, obj) if obj.event_id == event.pk else (None, None)
    if isinstance(obj, EventRound):
        return (obj, obj) if obj.track.event_id == event.pk else (None, None)
    if getattr(obj, "round_id", None):
        if obj.round.track.event_id != event.pk:
            return None, None
        # Module grants use the round ID in the current ACL schema.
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
    if event.creator_id == user.pk:
        return True
    target, typed_object = _object_scope(obj, event)
    module_models = {
        "registration_config": "registrationconfiguration",
        "jury_panel": "jurypanelconfiguration",
        "file_submission": "filesubmissionmanager",
        "support_file_config": "supportfileconfiguration",
        "attendance_configuration": "attendanceconfiguration",
        "team_configuration": "teamconfiguration",
        "cohort_config": "cohort",
    }
    suffix = code.removeprefix("create_").removeprefix("read_").removeprefix("update_").removeprefix("delete_")
    module_model = module_models.get(suffix)
    if module_model and obj is not None and isinstance(obj, EventRound):
        target = obj
        # Resolve the stored module content type without coupling the policy to app placement.
        from django.apps import apps
        typed_object = next((model for model in apps.get_models() if model._meta.model_name == module_model), None)
        if typed_object is None:
            return False
    if target is None:
        return False
    return AccessControl.objects.filter(
        user=user,
        event=event,
        content_type=ContentType.objects.get_for_model(typed_object),
        object_id=target.pk,
        code_name=code,
    ).exists()
