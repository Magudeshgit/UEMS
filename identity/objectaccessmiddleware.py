
from .permissionservice import PermissionService

class ObjectAccessMiddleware:
    """
    Middleware initiates the request object with user's object level permissions
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        permission_service = PermissionService(request.user)
        request.permission_service = permission_service
        response = self.get_response(request)
        return response