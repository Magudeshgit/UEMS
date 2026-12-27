from django.urls import path

from audit.views import event_audit

urlpatterns = [
    path("<uuid:uuid>/<str:event_name>/", event_audit, name="event_audit"),
]
