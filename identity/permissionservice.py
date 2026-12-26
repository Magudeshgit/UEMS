"""Compatibility facade over the central identity.policy authorization API."""
from provision.models import Event, EventRound, EventTrack
from .policy import EVENT_SCOPED_MODULE_MODELS, can


class PermissionService:
    def __init__(self, user):
        self.user = user

    def _is_event_creator(self, event):
        event_id = event.pk if isinstance(event, Event) else event
        return Event.objects.filter(pk=event_id, creator=self.user).exists()

    def can_create_events(self):
        return self.user.is_authenticated and self.user.groups.filter(name="event_creator").exists()

    def has_event_access(self, event_id):
        return self._is_event_creator(event_id) or can(self.user, "read_event_config", event_id) or can(self.user, "read_event", event_id)

    def can_update_event(self, event_id):
        event = Event.objects.filter(pk=event_id).first()
        return bool(event and event.active_state() != "Completed" and can(self.user, "update_event_config", event))

    def can_delete_event(self, event_id):
        event = Event.objects.filter(pk=event_id).first()
        return bool(event and event.active_state() != "Completed" and self._is_event_creator(event_id))

    def can_create_track(self, event_id):
        event = Event.objects.filter(pk=event_id).first()
        return bool(event and event.active_state() != "Completed" and can(self.user, "create_tracks", event))

    def can_update_track(self, track_id):
        track = EventTrack.objects.filter(pk=track_id).select_related("event").first()
        return bool(track and track.event.active_state() != "Completed" and can(self.user, "update_track_config", track.event, track))

    def can_delete_track(self, track_id):
        track = EventTrack.objects.filter(pk=track_id).select_related("event").first()
        return bool(track and track.event.active_state() != "Completed" and can(self.user, "delete_track_config", track.event, track))

    def can_create_round(self, track_id):
        track = EventTrack.objects.filter(pk=track_id).select_related("event").first()
        return bool(track and track.event.active_state() != "Completed" and can(self.user, "create_rounds", track.event, track))

    def can_update_round(self, round_id):
        round_obj = EventRound.objects.filter(pk=round_id).select_related("track__event").first()
        return bool(round_obj and round_obj.track.event.active_state() != "Completed" and can(self.user, "update_round_config", round_obj.track.event, round_obj))

    def can_delete_round(self, round_id):
        round_obj = EventRound.objects.filter(pk=round_id).select_related("track__event").first()
        return bool(round_obj and round_obj.track.event.active_state() != "Completed" and can(self.user, "delete_round_config", round_obj.track.event, round_obj))

    def _module_code(self, action, module_name):
        names = {
            "registrationconfiguration": "registration_config",
            "jurypanelconfiguration": "jury_panel",
            "filesubmissionmanager": "file_submission",
            "supportfileconfiguration": "support_file_config",
            "supportfileeventconfiguration": "support_file_config",
            "attendanceconfiguration": "attendance_configuration",
            "teamconfiguration": "team_configuration",
            "cohort": "cohort_config",
        }
        return f"{action}_{names.get(module_name, module_name)}"

    def _normalize_module_model(self, module_name):
        if module_name == "supportfileconfiguration":
            return "supportfileeventconfiguration"
        return module_name

    def can_create_module(self, module_name, event_id):
        event = Event.objects.filter(pk=event_id).first()
        if event is None or event.active_state() == "Completed":
            return False
        code = self._module_code("create", module_name)
        if self._is_event_creator(event.pk):
            return True
        return any(can(self.user, code, event, round_obj) for round_obj in EventRound.objects.filter(track__event=event))

    def can_update_module(self, module_name, round_id, event_id=None):
        obj = EventRound.objects.filter(pk=round_id).select_related("track__event").first()
        return bool(obj and obj.track.event.active_state() != "Completed" and (event_id is None or obj.track.event_id == event_id) and can(self.user, self._module_code("update", module_name), obj.track.event, obj))

    def can_delete_module(self, module_name, round_id, event_id=None):
        obj = EventRound.objects.filter(pk=round_id).select_related("track__event").first()
        return bool(obj and obj.track.event.active_state() != "Completed" and (event_id is None or obj.track.event_id == event_id) and can(self.user, self._module_code("delete", module_name), obj.track.event, obj))

    def viewable_module_objects(self, module_name, event_uuid):
        return self._module_queryset(module_name, event_uuid).filter(
            code_name=self._module_code("read", module_name)
        ).values_list("object_id", flat=True)

    def eligible_round_per_module(self, module_name, event_uuid):
        return self._eligible_by_action(module_name, event_uuid, "read")

    def create_eligible_rounds_per_module(self, module_name, event_uuid):
        return self._eligible_by_action(module_name, event_uuid, "create")

    def edit_eligible_rounds_per_module(self, module_name, event_uuid):
        return self._eligible_by_action(module_name, event_uuid, "update")

    def _eligible_by_action(self, module_name, event_uuid, action):
        event = Event.objects.filter(uuid=event_uuid).first()
        if event is None:
            return EventRound.objects.none().values_list("id", flat=True)
        code = self._module_code(action, module_name)
        rounds = EventRound.objects.filter(track__event=event)
        allowed_ids = [r.pk for r in rounds if can(self.user, code, event, r)]
        return rounds.filter(pk__in=allowed_ids).values_list("id", flat=True)

    def _module_queryset(self, module_name, event_uuid):
        from identity.models import AccessControl
        model_name = self._normalize_module_model(module_name)
        return AccessControl.objects.filter(user=self.user, content_type__model=model_name, event__uuid=event_uuid)

    def _can_event_module_action(self, action, module_name, event_uuid):
        event = Event.objects.filter(uuid=event_uuid).first()
        if event is None:
            return False
        if action != "read" and event.active_state() == "Completed":
            return False
        code = self._module_code(action, module_name)
        if module_name == "jurypanelconfiguration":
            if self._is_event_creator(event.pk):
                return True
            return any(can(self.user, code, event, round_obj) for round_obj in EventRound.objects.filter(track__event=event))
        return can(self.user, code, event, event)

    def can_read_es_module(self, module_name, event_uuid):
        return self._can_event_module_action("read", module_name, event_uuid)

    def can_create_es_module(self, module_name, event_uuid):
        return self._can_event_module_action("create", module_name, event_uuid)

    def can_update_es_module(self, module_name, event_uuid):
        return self._can_event_module_action("update", module_name, event_uuid)

    def can_delete_es_module(self, module_name, event_uuid):
        return self._can_event_module_action("delete", module_name, event_uuid)

    def can_read_module(self, module_name, event_id=None):
        if event_id is None:
            return False
        event = Event.objects.filter(pk=event_id).first()
        if event is None:
            return False
        if self._is_event_creator(event.pk):
            return True
        code = self._module_code("read", module_name)
        model_name = self._normalize_module_model(module_name)
        if model_name in EVENT_SCOPED_MODULE_MODELS:
            return can(self.user, code, event, event)
        return any(can(self.user, code, event, round_obj) for round_obj in EventRound.objects.filter(track__event=event))
