from django.core import signing
from django.shortcuts import redirect
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse
from django.core.exceptions import ObjectDoesNotExist
from .models import StudentProfile, FacultyProfile, ExternalStudentProfile, YearOfStudy, Department, BaseConfiguration, UserInvitation, AccessControlMap
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType

def generate_token(data: object, purpose="verification"):
    return signing.dumps({"data": data, "purpose": purpose}, 
                         salt="verification",
                         )

def validate_token(token, expiration=60*15): # Default expiration time of 15 minutes for verification tokens
    try:
        return signing.loads(token, salt = "verification", max_age = expiration)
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

def handle_invited_user_signup(user):
    user_invitations = list(UserInvitation.objects.filter(email=user.email, accepted=False))
    organizer_invitation = False
    for invitation in user_invitations:
        context_object = invitation.context_model.get_object_for_this_type(id=invitation.context_object_id)
        context_object.process_user_attachment(user)
        if (
            invitation.purpose == "Event Organizing Member"
            and invitation.context_model.model_class() is AccessControlMap
        ):
            organizer_invitation = True
        invitation.accepted = True
        invitation.save(update_fields=["accepted"])

    if organizer_invitation:
        organizer_group, _ = Group.objects.get_or_create(name="organizer")
        user.groups.add(organizer_group)

# A minimal function to enforce email verification before allowing access to the system. Can be extended in the future to include other verification mandates.
def verification_mandate(user):
    base_configuration = BaseConfiguration.objects.get(active = True)
    if user.verified or base_configuration.mandate_verification == False: return None

    token = send_verification_email(user)
    return redirect(reverse("verify_email_info", kwargs={"token": token}))


# EMail Functions

def send_verification_email(user):
    verification_token=generate_token({"user_id": user.id})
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
    return verification_token

# def send_jury_invite_mail(user_invitation: UserInvitation):
#     token = generate_token({"user_invitation_id": user_invitation.id, "purpose": "jury_invite"})

#     html_content = render_to_string('identity/email/invite_user_email.html', {
#         "invite_link": f"{settings.BASE_URL}{reverse('user_invite', kwargs={'token': token})}",
#         "BASE_URL": settings.BASE_URL,
#         "email": f"{user_invitation.email}",
#         "invited_by": user_invitation.invited_by.first_name + " " + user_invitation.invited_by.last_name,
#         "invite_type": "Event Organizer",
#         "event_name": user_invitation.event.event_name if user_invitation.event else "N/A",
#     })
    
#     send_mail(
#         subject="MCET UEMS - Invitation to Onboard as platform user",
#         message="Please click the link below to accept the invitation and create your account.",
#         from_email=settings.EMAIL_HOST_USER,
#         recipient_list=[user_invitation.email],
#         html_message=html_content,
#         fail_silently=False,
#     )
#     return token
