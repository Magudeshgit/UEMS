from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from audit.models import AuditEntry
from provision.models import Event


@login_required
@require_GET
def event_audit(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    if event.creator_id != request.user.pk:
        return HttpResponseForbidden("Only the event creator can view the audit log.")
    entries = AuditEntry.objects.filter(event=event).select_related("actor").order_by("-created_at", "-pk")
    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    return render(request, "audit/event_audit.html", {"event": event, "entries": page.object_list, "page_obj": page})
