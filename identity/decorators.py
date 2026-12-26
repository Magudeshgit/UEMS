from django.core.exceptions import PermissionDenied
from functools import wraps
from inspect import signature
from django.shortcuts import get_object_or_404
from provision.models import Event, EventRound

# Helper Utility
def _user_is_organizer(user):
    return user.is_authenticated and user.groups.filter(name="organizer").exists()

def _user_can_create_events(user):
    return user.groups.filter(name="event_creator").exists()

def _event_is_completed(event):
    from django.utils import timezone
    return event.event_end < timezone.now()

def is_organizer(func):
    def wrapper(request, *args, **kwargs):
        if _user_can_create_events(request.user) or _user_is_organizer(request.user):
            return func(request, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_create_events(func):
    def wrapper(request, *args, **kwargs):
        if _user_is_organizer(request.user) or request.permission_service.can_create_events():
            return func(request, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def has_event_access(func): # Permits event creator and users with permissions assigned by the creator
    def wrapper(request, uuid, *args, **kwargs):
        event = get_object_or_404(Event, uuid=uuid)
        if request.permission_service.has_event_access(event_id=event.id):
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
        event = get_object_or_404(Event, uuid=uuid)
        if _event_is_completed(event):
            raise PermissionDenied
        if request.permission_service._is_event_creator(event) or request.permission_service.can_update_event(event.id):
            return func(request, uuid, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_create_track(func):
    def wrapper(request, uuid, *args, **kwargs):
        event = get_object_or_404(Event, uuid=uuid)
        if _event_is_completed(event):
            raise PermissionDenied
        if request.permission_service._is_event_creator(event) or request.permission_service.can_create_track(event.id):
            return func(request, uuid, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_update_track(func):
    @wraps(func)
    def wrapper(request, uuid, track_id, *args, **kwargs):
        event = get_object_or_404(Event, uuid=uuid)
        track = get_object_or_404(event.tracks, pk=track_id)
        if _event_is_completed(event):
            raise PermissionDenied
        if request.permission_service._is_event_creator(event) or request.permission_service.can_update_track(track.id):
            return func(request, uuid, track_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_delete_track(func):
    @wraps(func)
    def wrapper(request, uuid, track_id, *args, **kwargs):
        event = get_object_or_404(Event, uuid=uuid)
        track = get_object_or_404(event.tracks, pk=track_id)
        if _event_is_completed(event):
            raise PermissionDenied
        if request.permission_service._is_event_creator(event) or request.permission_service.can_delete_track(track.id):
            return func(request, uuid, track_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_create_round(func):
    @wraps(func)
    def wrapper(request, uuid, track_id, *args, **kwargs):
        event = get_object_or_404(Event, uuid=uuid)
        track = get_object_or_404(event.tracks, pk=track_id)
        if _event_is_completed(event):
            raise PermissionDenied
        if request.permission_service._is_event_creator(event) or request.permission_service.can_create_round(track.id):
            return func(request, uuid, track_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

def can_update_round(func):
    @wraps(func)
    def wrapper(request, uuid, round_id, *args, **kwargs):
        event = get_object_or_404(Event, uuid=uuid)
        round_obj = get_object_or_404(EventRound, pk=round_id, track__event=event)
        if _event_is_completed(event):
            raise PermissionDenied
        if request.permission_service._is_event_creator(event) or request.permission_service.can_update_round(round_obj.id):
            return func(request, uuid, round_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper


def can_delete_round(func):
    @wraps(func)
    def wrapper(request, uuid, round_id, *args, **kwargs):
        event = get_object_or_404(Event, uuid=uuid)
        round_obj = get_object_or_404(EventRound, pk=round_id, track__event=event)
        if _event_is_completed(event):
            raise PermissionDenied
        if request.permission_service._is_event_creator(event) or request.permission_service.can_delete_round(round_obj.id):
            return func(request, uuid, round_id, *args, **kwargs)
        else:
            raise PermissionDenied
    return wrapper

# Module CUD Permissions
def can_create_module(module_name):
    def decorator(func):
        @wraps(func)
        def wrapper(request, uuid, *args, **kwargs):
            event = get_object_or_404(Event, uuid=uuid)
            if _event_is_completed(event):
                raise PermissionDenied
            if request.permission_service._is_event_creator(event) or request.permission_service.can_create_module(module_name, event.id):
                return func(request, uuid, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator

def can_read_module(module_name):
    def decorator(func):
        def wrapper(request, uuid, *args, **kwargs):
            event = get_object_or_404(Event, uuid=uuid)
            if request.permission_service._is_event_creator(event) or request.permission_service.can_read_module(module_name, event_id=event.id):
                return func(request, uuid, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator 

def can_update_module(module_name):
    def decorator(func):
        @wraps(func)
        def wrapper(request, uuid, event_name, round_id, *args, **kwargs):
            from provision.models import FileSubmissionManager, JuryPanelConfiguration, RegistrationConfiguration

            model = {
                "registrationconfiguration": RegistrationConfiguration,
                "jurypanelconfiguration": JuryPanelConfiguration,
                "filesubmissionmanager": FileSubmissionManager,
            }.get(module_name)
            if model is None:
                raise PermissionDenied
            event = get_object_or_404(Event, uuid=uuid)
            if _event_is_completed(event):
                raise PermissionDenied
            bound = signature(func).bind_partial(request, uuid, event_name, round_id, *args, **kwargs)
            config_id = bound.arguments.get("config_id")
            config = get_object_or_404(model, pk=config_id, round__track__event=event)
            if config.round_id != round_id:
                raise PermissionDenied
            if request.permission_service._is_event_creator(event) or request.permission_service.can_update_module(module_name, config.round_id, event_id=event.id):
                return func(request, uuid, event_name, round_id, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator

def can_delete_module(module_name):
    def decorator(func):
        @wraps(func)
        def wrapper(request, uuid, event_name, round_id, *args, **kwargs):
            from provision.models import FileSubmissionManager, JuryPanelConfiguration, RegistrationConfiguration

            model = {
                "registrationconfiguration": RegistrationConfiguration,
                "jurypanelconfiguration": JuryPanelConfiguration,
                "filesubmissionmanager": FileSubmissionManager,
            }.get(module_name)
            if model is None:
                raise PermissionDenied
            event = get_object_or_404(Event, uuid=uuid)
            if _event_is_completed(event):
                raise PermissionDenied
            bound = signature(func).bind_partial(request, uuid, event_name, round_id, *args, **kwargs)
            config_id = bound.arguments.get("config_id")
            config = get_object_or_404(model, pk=config_id, round__track__event=event)
            if config.round_id != round_id:
                raise PermissionDenied
            if request.permission_service._is_event_creator(event) or request.permission_service.can_delete_module(module_name, config.round_id, event_id=event.id):
                return func(request, uuid, event_name, round_id, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator



# for ES Modules
def can_create_es_module(module_name):
    def decorator(func):
        @wraps(func)
        def wrapper(request, uuid, event_name, *args, **kwargs):
            event = get_object_or_404(Event, uuid=uuid)
            if _event_is_completed(event):
                raise PermissionDenied
            if request.permission_service._is_event_creator(event.id) or request.permission_service.can_create_es_module(module_name, uuid):
                return func(request, uuid, event_name, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator

def can_update_es_module(module_name):
    def decorator(func):
        @wraps(func)
        def wrapper(request, uuid, event_name, *args, **kwargs):
            event = get_object_or_404(Event, uuid=uuid)
            if _event_is_completed(event):
                raise PermissionDenied
            if request.permission_service._is_event_creator(event.id) or request.permission_service.can_update_es_module(module_name, uuid):
                return func(request, uuid, event_name, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator

def can_delete_es_module(module_name):
    def decorator(func):
        @wraps(func)
        def wrapper(request, uuid, event_name, *args, **kwargs):
            event = get_object_or_404(Event, uuid=uuid)
            if _event_is_completed(event):
                raise PermissionDenied
            if request.permission_service._is_event_creator(event.id) or request.permission_service.can_delete_es_module(module_name, uuid):
                return func(request, uuid, event_name, *args, **kwargs)
            else:
                raise PermissionDenied
        return wrapper
    return decorator
