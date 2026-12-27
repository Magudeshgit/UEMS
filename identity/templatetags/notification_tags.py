from django import template

from identity.models import Notification

register = template.Library()


@register.simple_tag
def notification_summary(user):
    if not getattr(user, "is_authenticated", False):
        return {"unread_count": 0, "recent": []}
    notifications = Notification.objects.filter(user=user).order_by("-created_at", "-pk")
    return {
        "unread_count": notifications.filter(read_at__isnull=True).count(),
        "recent": list(notifications[:5]),
    }
