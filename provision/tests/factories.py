from datetime import timedelta

from django.utils import timezone

from identity.tests.factories import make_user
from provision.models import Event, EventRound, EventTrack


def make_event(creator=None, *, name="Test Event", **fields):
    creator = creator or make_user("creator@example.test")
    start = timezone.now() + timedelta(days=2)
    return Event.objects.create(
        event_name=name,
        event_start=fields.pop("event_start", start),
        event_end=fields.pop("event_end", start + timedelta(days=3)),
        event_venue=fields.pop("event_venue", "Test Hall"),
        event_generic=fields.pop("event_generic", "EXECUTION"),
        organizer_name=fields.pop("organizer_name", "Test Organizer"),
        creator=creator,
        **fields,
    )


def make_round(event=None, creator=None, *, name="Test Round", **fields):
    creator = creator or (event.creator if event else make_user("round-owner@example.test"))
    event = event or make_event(creator, name="Round Test Event")
    track, _ = EventTrack.objects.get_or_create(
        event=event,
        track_name="Factory Track",
        defaults={"creator": creator},
    )
    start = timezone.now() + timedelta(days=2)
    return EventRound.objects.create(
        track=track,
        round_name=name,
        round_generic=fields.pop("round_generic", "PUBLIC"),
        round_mode=fields.pop("round_mode", "OFFLINE"),
        round_start=fields.pop("round_start", start),
        round_end=fields.pop("round_end", start + timedelta(days=1)),
        round_venue=fields.pop("round_venue", "Test Hall"),
        creator=creator,
        **fields,
    )
