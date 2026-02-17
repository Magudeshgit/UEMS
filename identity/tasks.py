from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string

@shared_task
def send_verification_email(user_details, verification_token, current_url):
    html_content = render_to_string('identity/email/verification_email.html', {
        "VERIFICATION_LINK": f"{current_url}verify-email/{verification_token}/",
        "BASE_URL": current_url,
        "name": f"{user_details['name']}",
        "user_type": user_details['user_type'],
        "RegistrationDate": user_details['RegistrationDate'],
        "UserEmail": user_details['UserEmail'],
    })
    send_mail(
        subject="MCET UEMS - Verify Your UEMS Account",
        message="Please verify your email address to complete your registration.",
        from_email=settings.EMAIL_HOST_USER,
        recipient_list=[user_details['UserEmail']],
        html_message=html_content,
        fail_silently=False,
    )