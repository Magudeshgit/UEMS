from provision.models import EventRound, Event
from .models import AccessControl
class PermissionService:
    def __init__(self, user):
        self.user = user
        if user.is_authenticated:
            self.user_permissions = AccessControl.objects.filter(user=user)

    def _is_event_creator(self, event):
        if (isinstance(event, Event)):
            return self.user.created_events.filter(id=event.id).exists()
        return self.user.created_events.filter(id=event).exists()
    
    def can_create_events(self):
        return self.user.groups.filter(name="event_creator").exists()
    
    def has_event_access(self, event_id):
        return self._is_event_creator(event_id) or self.user_permissions.filter(content_type__model="event", object_id=event_id).exists()

    # Event, Track, Round Permissions

    # Event Permissions
    def can_update_event(self, event_id):
        return self.user_permissions.filter(content_type__model="event", object_id=event_id, code_name__icontains="update").exists()
    
    def can_delete_event(self, event_id):
        return self._is_event_creator(event_id)
    
    # Track Permissions
    def can_create_track(self, event_id):
        return self._is_event_creator(event_id) or self.user_permissions.filter(content_type__model="event", object_id=event_id, code_name__icontains="create_tracks").exists()
    
    def can_update_track(self, track_id):
        return self._is_event_creator(track_id) or self.user_permissions.filter(content_type__model="eventtrack", object_id=track_id, code_name__icontains="update_track").exists()
   
    def can_delete_track(self, track_id):
        return self._is_event_creator(track_id) or self.user_permissions.filter(content_type__model="eventtrack", object_id=track_id, code_name__icontains="delete_track").exists()

    # Round Permissions
    def can_create_round(self, track_id):
        return self.user_permissions.filter(content_type__model="eventtrack", object_id=track_id, code_name__icontains="create_rounds").exists()
    
    def can_update_round(self, round_id):
        return self.user_permissions.filter(content_type__model="eventround", object_id=round_id, code_name__icontains="update_round").exists()

    def can_delete_round(self, round_id):
        return self.user_permissions.filter(content_type__model="eventround", object_id=round_id, code_name__icontains="delete_round").exists()
    
    # Module CUD Operations
    def can_create_module(self, module_name, event_id):
        return self.user_permissions.filter(content_type__model=module_name, event__id=event_id, code_name__icontains="create").exists()

    def can_update_module(self, module_name, round_id):
        return self.user_permissions.filter(content_type__model=module_name, object_id = round_id, code_name__icontains="update").exists()
    
    def can_delete_module(self, module_name, round_id):
        return self.user_permissions.filter(content_type__model=module_name, object_id=round_id, code_name__icontains="delete").exists()
    
    def viewable_module_objects(self, module_name, event_uuid):
        return self.user_permissions.filter(content_type__model=module_name, event__uuid=event_uuid).values_list("object_id", flat=True)
    
    def eligible_round_per_module(self, module_name, event_uuid):
        if self._is_event_creator(Event.objects.get(uuid=event_uuid).id):
            return EventRound.objects.filter(track__event__uuid=event_uuid).values_list("id", flat=True)
        
        round_ids = self.user_permissions.filter(content_type__model=module_name, event__uuid=event_uuid).values_list("object_id", flat=True)
        return round_ids
    
    def create_eligible_rounds_per_module(self, module_name, event_uuid):
        if self._is_event_creator(Event.objects.get(uuid=event_uuid).id):
            return EventRound.objects.filter(track__event__uuid=event_uuid).values_list("id", flat=True)
        
        round_ids = self.user_permissions.filter(content_type__model=module_name, code_name__icontains="create", event__uuid=event_uuid).values_list("object_id", flat=True)
        return round_ids

    def edit_eligible_rounds_per_module(self, module_name, event_uuid):
        if self._is_event_creator(Event.objects.get(uuid=event_uuid).id):
            return EventRound.objects.filter(track__event__uuid=event_uuid).values_list("id", flat=True)
        round_ids = self.user_permissions.filter(content_type__model=module_name, code_name__icontains="update", event__uuid=event_uuid).values_list("object_id", flat=True)
        return round_ids
    
    # es stands for event-scoped
    def can_read_es_module(self, module_name, event_uuid):
        event = Event.objects.get(uuid=event_uuid)
        return self.user_permissions.filter(content_type__model=module_name, event=event).exists()
    
    def can_create_es_module(self, module_name, event_uuid):
        event = Event.objects.get(uuid=event_uuid)
        return self.user_permissions.filter(content_type__model=module_name, event=event, code_name__icontains="create").exists()
    
    def can_update_es_module(self, module_name, event_uuid):
        event = Event.objects.get(uuid=event_uuid)
        return self.user_permissions.filter(content_type__model=module_name, event=event, code_name__icontains="update").exists()
    
    def can_delete_es_module(self, module_name, event_uuid):
        event = Event.objects.get(uuid=event_uuid)
        return self.user_permissions.filter(content_type__model=module_name, event=event, code_name__icontains="delete").exists()
    
    # Not in use
    def can_read_module(self, module_name) :
        return self.user_permissions.filter(content_type__model=module_name).exists()