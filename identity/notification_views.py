from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponseNotFound
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from identity.models import Notification
from identity.notification_services import mark_all_read, mark_read


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(user=request.user).order_by("-created_at", "-pk")
    page = Paginator(notifications, 25).get_page(request.GET.get("page"))
    return render(request, "identity/notifications.html", {
        "notifications": page.object_list,
        "page_obj": page,
        "unread_count": notifications.filter(read_at__isnull=True).count(),
    })


@login_required
def notification_detail(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
    if request.method == "POST":
        mark_read(request.user, notification.pk)
    return render(request, "identity/notification_detail.html", {"notification": notification})


@login_required
@require_POST
def notification_mark_read(request, notification_id):
    notification = mark_read(request.user, notification_id)
    if notification is None:
        return HttpResponseNotFound("Notification not found.")
    return redirect("notification_list")


@login_required
@require_POST
def notifications_mark_all_read(request):
    mark_all_read(request.user)
    return redirect("notification_list")

