from django.core.exceptions import PermissionDenied
from provision.models import Event

# Helper Utility
def _user_is_organizer(user):
    return user.is_authenticated and user.groups.filter(name="organizer").exists()

def is_organizer(func):
    def wrapper(request, *args, **kwargs):
        if _user_is_organizer(request.user):
            return func(request, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def has_event_access(func): # Permits event creator and users with permissions assigned by the creator
    def wrapper(request, uuid, *args, **kwargs):
        if request.permission_service.has_event_access(event_id=Event.objects.get(uuid=uuid).id):
            return func(request, uuid, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def is_event_creator(func):
    def wrapper(request, uuid, *args, **kwargs):
        if request.user.created_events.filter(uuid=uuid).exists():
            return func(request, uuid, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper    

def can_update_event(func):
    def wrapper(request, uuid, *args, **kwargs):
        if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_update_event(Event.objects.get(uuid=uuid).id):
            return func(request, uuid, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_create_track(func):
    def wrapper(request, uuid, *args, **kwargs):
        if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_create_track(Event.objects.get(uuid=uuid).id):
            return func(request, uuid, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_update_track(func):
    def wrapper(request, uuid, track_id, *args, **kwargs):
        if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_update_track(track_id):
            return func(request, uuid, track_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_delete_track(func):
    def  wrapper(request, uuid, track_id, *args, **kwargs):
        if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_delete_track(track_id):
            return func(request, uuid, track_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_create_round(func):
    def wrapper(request, uuid, track_id, *args, **kwargs):
        if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_create_round(track_id):
            return func(request, uuid, track_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_update_round(func):
    def wrapper(request, uuid, round_id, *args, **kwargs):
        if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_update_round(round_id):
            return func(request, uuid, round_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper


def can_delete_round(func):
    def wrapper(request, uuid, round_id, *args, **kwargs):
        if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_delete_round(round_id):
            return func(request, uuid, round_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

# Module CUD Permissions
def can_create_module(module_name):
    def decorator(func):
        def wrapper(request, uuid, module_id, *args, **kwargs):
            if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_create_module(module_name, module_id):
                return func(request, uuid, module_id, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator

def can_read_module(module_name):
    def decorator(func):
        def wrapper(request, uuid, *args, **kwargs):
            if request.user.created_events.filter(uuid=uuid).exists() or request.user.accesscontrol_set.filter(event__uuid=uuid, content_type__model=module_name).exists():
                return func(request, uuid, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator 

def can_update_module(module_name):
    def decorator(func):
        def wrapper(request, uuid, module_id, *args, **kwargs):
            if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_update_module(module_name, module_id):
                return func(request, uuid, module_id, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator

def can_delete_module(module_name):
    def decorator(func):
        def wrapper(request, uuid, module_id, *args, **kwargs):
            if request.permission_service._is_event_creator(Event.objects.get(uuid=uuid).id) or request.permission_service.can_delete_module(module_name, module_id):
                return func(request, uuid, module_id, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator