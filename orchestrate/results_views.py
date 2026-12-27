from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from identity.policy import can as policy_can
from orchestrate.models import ProgressionState
from orchestrate.services.evaluations import round_rankings
from orchestrate.services.results import apply_top_n, publish_results, set_progression, unpublish_results
from participate.models import RegistrationMember
from provision.models import Event, EventRound


@login_required
@require_http_methods(["GET", "POST"])
def round_results(request, uuid, event_name, round_id):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    round_obj = get_object_or_404(
        EventRound.objects.select_related("track__event"),
        pk=round_id, track__event=event,
    )
    if not policy_can(request.user, "read_jury_panel", event, round_obj):
        raise PermissionDenied
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "set-status":
                registration = round_obj.registrations.get(pk=request.POST.get("registration_id"))
                set_progression(
                    request.user, registration, round_obj, request.POST.get("status"),
                    request.POST.get("attested_member"),
                )
            elif action == "top-n":
                try:
                    count = int(request.POST.get("count", ""))
                except (TypeError, ValueError) as exc:
                    raise ValidationError("Top-N must be a positive whole number.") from exc
                attested = {
                    registration.pk: request.POST.get(f"attested_{registration.pk}")
                    for registration in round_obj.registrations.all()
                }
                apply_top_n(request.user, round_obj, count, attested)
            elif action == "publish":
                publish_results(request.user, round_obj)
            elif action == "unpublish":
                unpublish_results(request.user, round_obj)
            else:
                raise ValidationError("Unknown results action.")
        except (PermissionDenied, ValidationError, ValueError, TypeError, KeyError) as exc:
            rows = round_rankings(round_obj)
            return render(request, "orchestrate/round_results.html", _context(request.user, round_obj, rows, str(exc)), status=400)
        return redirect(reverse("round_results", kwargs={
            "uuid": event.uuid, "event_name": event.event_name, "round_id": round_obj.pk,
        }))
    return render(request, "orchestrate/round_results.html", _context(
        request.user, round_obj, round_rankings(round_obj),
    ))


def _context(user, round_obj, rankings, error=None):
    rows = []
    for row in rankings:
        registration = row["registration"]
        members = list(RegistrationMember.objects.filter(
            registration=registration, round=round_obj,
        ).select_related("user").order_by("user__last_name", "user__first_name"))
        choices = [member.user for member in members] or [registration.registrar]
        state = ProgressionState.objects.filter(registration=registration, round=round_obj).first()
        rows.append({**row, "members": choices, "state": state})
    return {
        "round": round_obj,
        "event": round_obj.track.event,
        "rows": rows,
        "error": error,
        "can_publish": round_obj.track.event.creator_id == user.pk,
    }
