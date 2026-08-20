from .models import UserInvitation
from django.core.mail import send_mail, EmailMultiAlternatives, get_connection
from django.conf import settings
from .helpers import generate_token
import uuid
from django.urls import reverse
from django.template.loader import render_to_string
from django.contrib.contenttypes.models import ContentType

def send_onboarding_invitations(invited_users, event, context_model, context_object_id, purpose):
    connection = get_connection()
    total_invitations = []
    total_emails = []
    for email in invited_users:
        # Create UserInvitation entry
        invitation = UserInvitation(
            uuid=uuid.uuid4(),
            email=email,
            invited_by=context_model.objects.get(id=context_object_id).creator,
            event=event,
            context_model=ContentType.objects.get_for_model(context_model),
            context_object_id=context_object_id,
            purpose=purpose
        )
        token = generate_token({"user_invitation_uuid": str(invitation.uuid), "purpose": "jury_invite"})

        # Accumulate invitations for bulk creation and emails for sending
        email = EmailMultiAlternatives(
            subject="MCET UEMS - Invitation to Onboard as platform user",
            body=f"Please click the link below({settings.BASE_URL}{reverse('user_invite', kwargs={'invite_token': token})}) to accept the invitation and create your account.",
            from_email=settings.EMAIL_HOST_USER,
            to=[email],
        )
        html_content = render_to_string('identity/email/invite_user_email.html', {
                "invite_link": f"{settings.BASE_URL}{reverse('user_invite', kwargs={'invite_token': token})}",
                "BASE_URL": settings.BASE_URL,
                "email": email,
                "invited_by": invitation.invited_by.first_name + " " + invitation.invited_by.last_name,
                "invite_type": purpose,
                "event_name": invitation.event.event_name if invitation.event else "N/A",
        })

        email.attach_alternative(html_content, "text/html")
        total_emails.append(email)
        total_invitations.append(invitation)

    invites = UserInvitation.objects.bulk_create(total_invitations)
    connection.send_messages(total_emails)
    print(f"Sent {len(total_emails)} onboarding invitations for {purpose}.")
    return invites