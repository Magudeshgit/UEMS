from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseForbidden
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from identity.policy import can
from identity.models import CustomUser
from provision.models import Cohort, Event
from provision.services.cohorts import add_cohort_emails, delete_cohort


def _context(event, user, form=None):
    cohorts = Cohort.objects.filter(creator=event.creator).prefetch_related("members").order_by("cohort_name")
    return {"event": event, "cohorts": cohorts, "form": form}


def _owner_can(user, code, event, cohort=None):
    return user.pk == event.creator_id and can(user, code, event, cohort)


@login_required
def cohort_list(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    if not _owner_can(request.user, "read_cohort_config", event):
        return HttpResponseForbidden("You do not have permission to manage cohorts for this event.")
    return render(request, "orchestrate/cohorts.html", _context(event, request.user))


@login_required
def cohort_create(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    if not _owner_can(request.user, "create_cohort_config", event):
        return HttpResponseForbidden("You do not have permission to manage cohorts for this event.")
    if request.method == "POST":
        name = request.POST.get("cohort_name", "").strip()
        if not name:
            return render(request, "orchestrate/cohorts.html", _context(event, request.user), status=400)
        cohort = Cohort.objects.create(
            cohort_name=name, cohort_description=request.POST.get("cohort_description", "").strip(),
            creator=event.creator,
        )
        return redirect("cohort_list", uuid=event.uuid, event_name=event.event_name)
    return render(request, "orchestrate/cohorts.html", _context(event, request.user))


@login_required
@require_POST
def cohort_update(request, uuid, event_name, cohort_id):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    cohort = get_object_or_404(Cohort, pk=cohort_id, creator=event.creator)
    if not _owner_can(request.user, "update_cohort_config", event, cohort):
        return HttpResponseForbidden("You do not have permission to manage cohorts for this event.")
    action = request.POST.get("action")
    if action == "save":
        name = request.POST.get("cohort_name", "").strip()
        if not name:
            return render(request, "orchestrate/cohorts.html", _context(event, request.user), status=400)
        cohort.cohort_name = name
        cohort.cohort_description = request.POST.get("cohort_description", "").strip()
        cohort.save(update_fields=["cohort_name", "cohort_description"])
    elif action == "add_csv":
        report = add_cohort_emails(cohort, request.POST.get("emails_csv", ""))
        messages.info(request, f"Added {len(report['added'])}; unknown: {', '.join(report['unknown']) or 'none'}; duplicates: {', '.join(report['duplicates']) or 'none'}.")
    elif action == "add_search":
        member = get_object_or_404(CustomUser, pk=request.POST.get("user_id"))
        cohort.members.add(member)
    elif action == "remove_member":
        cohort.members.remove(get_object_or_404(CustomUser, pk=request.POST.get("user_id")))
    else:
        return render(request, "orchestrate/cohorts.html", _context(event, request.user), status=400)
    return redirect("cohort_list", uuid=event.uuid, event_name=event.event_name)


@login_required
@require_POST
def cohort_delete(request, uuid, event_name, cohort_id):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    cohort = get_object_or_404(Cohort, pk=cohort_id, creator=event.creator)
    if not _owner_can(request.user, "delete_cohort_config", event, cohort):
        return HttpResponseForbidden("You do not have permission to manage cohorts for this event.")
    try:
        delete_cohort(cohort, request.user, event)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    return redirect("cohort_list", uuid=event.uuid, event_name=event.event_name)


@login_required
def cohort_search(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    if not _owner_can(request.user, "read_cohort_config", event):
        return HttpResponseForbidden("Only the event owner can manage cohorts.")
    query = request.GET.get("q", "").strip()
    users = CustomUser.objects.none()
    if query:
        users = CustomUser.objects.filter(Q(email__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query)).order_by("email")[:25]
    return render(request, "orchestrate/cohorts.html", {**_context(event, request.user), "search_users": users, "query": query})
