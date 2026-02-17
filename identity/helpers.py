from django.core import signing
from django.shortcuts import redirect
from .models import StudentProfile, FacultyProfile, ExternalStudentProfile, YearOfStudy, Department, BaseConfiguration
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse


def generate_token(user_id):
    return signing.dumps({"user_id": user_id, "purpose": "account_verification"}, 
                         salt="verification",
                         )

def validate_token(token):
    try:
        return signing.loads(token, salt = "verification", max_age = 60 * 15)
    except (signing.BadSignature, signing.SignatureExpired) as e:
        return None

def create_user_profile(user, user_type, data):
    profile = None
    if user_type == "student": 
        profile = StudentProfile.objects.create(
            user=user,
            year_of_study=YearOfStudy.objects.get(id=data.get("year_of_study")),
            register_number=data.get("register_number"),
            department = Department.objects.get(id=data.get("department")),
            is_ug = True if data.get("programme") == "ug" else False
        )
    elif user_type == "faculty":
        profile = FacultyProfile.objects.create(
            user=user,
            department=Department.objects.get(id=data.get("department")),
            designation=data.get("designation"),
            name_prefix=data.get("name_prefix"),
        )
    else:
        profile = ExternalStudentProfile.objects.create(
                user=user,
                year_of_study=YearOfStudy.objects.get(id=data.get("year_of_study")),
                register_number=data.get("register_number"),
                department = Department.objects.get(id=data.get("department")),
                state = data.get("state"),
                country = data.get("country"),  
                institution_name = data.get("institution_name"),
                is_ug = True if data.get("programme") == "ug" else False
                )
    return profile

# A minimal function to enforce email verification before allowing access to the system. Can be extended in the future to include other verification mandates.
def verification_mandate(user):
    base_configuration = BaseConfiguration.objects.get(active = True)
    if user.verified or base_configuration.mandate_verification == False: return None

    send_verification_email(user)
    return redirect(reverse("verify_email_info", kwargs={"user_id": generate_token(str(user.id))}))

def send_verification_email(user):
    verification_token=generate_token(user.id)
    user_details = {
        "name": f"{user.first_name} {user.last_name}",
        "user_type": user.get_user_type().capitalize(),
        "RegistrationDate": user.date_joined.strftime("%B %d, %Y"),
        "UserEmail": user.email,
    }

    html_content = render_to_string('identity/email/verification_email.html', {
        "VERIFICATION_LINK": f"{settings.BASE_URL}{reverse('verify_email', kwargs={'token': verification_token})}",
        "BASE_URL": settings.BASE_URL,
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