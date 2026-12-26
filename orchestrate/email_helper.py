from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Value
from django.db.models.functions import Concat
from django.urls import reverse

from identity.notifications import notify


def send_jury_invitation_email(to_user_group, panel):
    event = panel.round.track.event
    co_juries = list(panel.juries.annotate(full_name=Concat("first_name", Value(" "), "last_name")).values_list("full_name", flat=True))
    window_start = panel.judging_window_start.strftime("%b %d, %Y %I:%M %p") if panel.judging_window_start else ""
    window_end = panel.judging_window_end.strftime("%b %d, %Y %I:%M %p") if panel.judging_window_end else ""
    for user in to_user_group:
        notify(user, "orchestrate/email/jury_invite.html", {
            "signin_link": f"{settings.BASE_URL}{reverse('signin')}",
            "member": {
                "first_name": user.first_name,
                "last_name": user.last_name,
                "get_full_name": user.get_full_name(),
                "email": user.email,
            },
            "event": {"event_name": event.event_name},
            "config": {
                "jury_panel_name": panel.jury_panel_name,
                "round": {"round_name": panel.round.round_name},
                "judging_window_start": window_start,
                "judging_window_end": window_end,
            },
            "cojuries": co_juries,
            "subject": "MCET UEMS - Invitation to Join as Jury Member",
            "text": f"Please sign in to UEMS: {settings.BASE_URL}{reverse('signin')}",
        }, f"jury-panel:{panel.pk}:user:{user.pk}")
