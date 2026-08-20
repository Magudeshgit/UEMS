
from .permissionservice import PermissionService
from django.core.exceptions import PermissionDenied
from django.shortcuts import render

class custom403page:
    """
    Middleware initiates the request object with user's object level permissions
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try: return self.get_response(request)
        except PermissionDenied as e:
            return render(request, "identity/403.html", status=403)