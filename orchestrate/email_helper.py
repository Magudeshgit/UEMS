from django.core.mail import send_mail, EmailMultiAlternatives, get_connection
from django.conf import settings
import uuid
from django.urls import reverse
from django.template.loader import render_to_string
from django.contrib.contenttypes.models import ContentType
from django.db.models.functions import Concat
from django.db.models import Value

def send_jury_invitation_email(to_user_group, panel):
    connection = get_connection()
    total_invitations = []
    total_emails = []
    for user in to_user_group:
        # May include EMAIL Log add in DB in future

        # Accumulate invitations for bulk creation and emails for sending
        email = EmailMultiAlternatives(
            subject="MCET UEMS - Invitation to Join as Jury Member",
            body=f"Please click the link below({settings.BASE_URL}/identity/signin) to signin to your account.",
            from_email=settings.EMAIL_HOST_USER,
            to=[user.email],
        )
        html_content = render_to_string('orchestrate/email/jury_invite.html', {
                "signin_link": f"{settings.BASE_URL}/identity/signin",
                "member": user,
                "event": panel.round.track.event,
                "config": panel,
                "cojuries": panel.juries.annotate(
                                full_name=Concat('first_name', Value(' '), 'last_name')
                            ).values_list('full_name', flat=True)
        })

        email.attach_alternative(html_content, "text/html")
        total_emails.append(email)

    connection.send_messages(total_emails)
    print(f"Sent {len(total_emails)} jury invitations")