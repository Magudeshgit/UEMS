from django.contrib.auth.decorators import login_required
from django.db.models import Q
import re
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from provision.models import Event


@login_required(login_url="signup")
def dashboard(request):
    return render(request, "participate/dashboard.html")


def event_discovery(request):
    today = timezone.localdate()
    events = Event.objects.filter(status="PUBLISHED", event_start__date__gte=today)
    query = request.GET.get("q", "").strip()
    tag = request.GET.get("tag", "").strip()
    date_from = parse_date(request.GET.get("date_from", ""))
    date_to = parse_date(request.GET.get("date_to", ""))
    if query:
        events = events.filter(Q(event_name__icontains=query) | Q(event_short_description__icontains=query))
    if tag:
        events = events.filter(event_tags__iregex=rf"(^|,\s*){re.escape(tag)}(\s*,|$)")
    if date_from:
        events = events.filter(event_end__date__gte=date_from)
    if date_to:
        events = events.filter(event_start__date__lte=date_to)
    return render(request, "participate/event_discovery.html", {
        "events": events.order_by("event_start"), "query": query, "tag": tag,
        "date_from": request.GET.get("date_from", ""), "date_to": request.GET.get("date_to", ""),
    })


def _registration_state(round_obj, now):
    config = getattr(round_obj, "registrationconfiguration", None)
    if config is None or config.registration_start >= config.registration_end:
        return False, "Registration is not set up for this round."
    if now < config.registration_start:
        return False, f"Registration opens {timezone.localtime(config.registration_start).strftime('%b %d, %Y at %I:%M %p %Z')}."
    if now >= config.registration_end:
        return False, "Registration is closed for this round."
    return True, "Registration is open."


def event_detail(request, uuid, event_name):
    event = get_object_or_404(
        Event.objects.prefetch_related("tracks__rounds__registrationconfiguration"),
        uuid=uuid, event_name=event_name, status="PUBLISHED",
    )
    now = timezone.now()
    rounds = [
        {"round": round_obj, "registration_available": _registration_state(round_obj, now)[0],
         "registration_message": _registration_state(round_obj, now)[1]}
        for track in event.tracks.all() for round_obj in track.rounds.all()
    ]
    return render(request, "participate/event_detail.html", {"event": event, "rounds": rounds})
