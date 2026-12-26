from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from .models import UserInvitation
from .helpers import generate_token
from .notifications import notify


def send_onboarding_invitations(invited_users, event, context_model, context_object_id, purpose):
    source = context_model.objects.get(id=context_object_id)
    invitations = []
    for email in invited_users:
        invitation = UserInvitation.objects.create(
            email=email,
            invited_by=source.creator,
            event=event,
            context_model=ContentType.objects.get_for_model(context_model),
            context_object_id=context_object_id,
            purpose=purpose,
        )
        token = generate_token({"user_invitation_uuid": str(invitation.uuid), "purpose": "jury_invite"}, purpose="invite")
        invite_link = f"{settings.BASE_URL}{reverse('user_invite', kwargs={'invite_token': token})}"
        notify(email, "identity/email/invite_user_email.html", {
            "invite_link": invite_link,
            "BASE_URL": settings.BASE_URL,
            "email": email,
            "invited_by": source.creator.get_full_name(),
            "invite_type": purpose,
            "event_name": event.event_name if event else "N/A",
            "subject": "MCET UEMS - Invitation to Onboard as platform user",
            "text": f"Please accept your invitation: {invite_link}",
        }, f"invitation:{invitation.uuid}")
        invitations.append(invitation)
    return invitations
