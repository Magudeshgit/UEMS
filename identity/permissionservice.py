from .models import AccessControl
class PermissionService:
    def __init__(self, user):
        self.user = user
        if user.is_authenticated:
            self.user_permissions = AccessControl.objects.filter(user=user)

    def _is_event_creator(self, event_id):
        return self.user.created_events.filter(id=event_id).exists()
    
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
    def can_create_module(self, module_name, module_id):
        return self.user_permissions.filter(content_type__model=module_name, object_id=module_id, code_name__icontains="create").exists()
    
    def can_update_module(self, module_name, module_id):
        return self.user_permissions.filter(content_type__model=module_name, object_id=module_id, code_name__icontains="update").exists()
    
    def can_delete_module(self, module_name, module_id):
        return self.user_permissions.filter(content_type__model=module_name, object_id=module_id, code_name__icontains="delete").exists()