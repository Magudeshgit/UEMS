from .models import AccessControl, CustomUser
from django.core.exceptions import PermissionDenied

def isEventCreator(view_func):
    # Write case to allow super user: After development
    def wrapper(request, **kwargs):
        if request.user.groups.filter(name = "event_creator").exists():
            return view_func(request, **kwargs)
        else:
            raise PermissionDenied
    return wrapper
            