from django.shortcuts import render, redirect
from django.urls import reverse, reverse_lazy
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import Group
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist
from django.contrib.auth.views import PasswordResetView
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest
from django.contrib.messages.views import SuccessMessageMixin
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from django.shortcuts import get_object_or_404
from itertools import groupby

from provision.models import Event, EventTrack, EventRound, FileSubmissionManager, RegistrationConfiguration, TeamConfiguration, JuryPanelConfiguration, FileSubmissionConfiguration, Cohort, AttendanceConfiguration
from identity.models import AccessControl, AccessControlMap, UserInvitation
from identity.decorators import is_event_creator

from .models import BaseConfiguration, YearOfStudy, Department, StudentProfile, ExternalStudentProfile, FacultyProfile, CustomUser, AccessControl
from .formvalidator import RegisterForm
from .helpers import generate_token, validate_token, create_user_profile, verification_mandate, send_verification_email, handle_invited_user_signup
from .invitedonboard import send_onboarding_invitations

def signin(request):
    base_configuration = BaseConfiguration.objects.get(active = True)
    return render(request, 'identity/signin.html', {"base_configuration": base_configuration})
def signup(request):
    base_configuration = BaseConfiguration.objects.get(active = True)
    yos = YearOfStudy.objects.all()
    dept = Department.objects.all()
    return render(request, 'identity/signup.html', {"base_configuration": base_configuration,
                                                    "yos": yos,
                                                    "depts": dept
                                                    })

def invited_signup(request, invite_token):
    # Invite token is a signed token containing the user_invitation_id, which can be used to fetch the invitation details and pre-fill the signup form. This ensures that only the intended recipient can use the invite link, and also allows us to track whether an invitation has been accepted or not.
    validated_token = validate_token(invite_token, expiration=60*60*24*7) # 7 day expiration for invite tokens
    token_data = validated_token['data'] if validated_token else None

    if token_data is None:
        messages.error(request, "Invalid or expired invitation link.")
        return redirect("signup")
    
    try:
        user_invite = UserInvitation.objects.get(uuid=token_data.get("user_invitation_uuid"))
        if user_invite.accepted:
            messages.warning(request, "This invitation has already been accepted, please sign in.")
            return redirect("signin")
        
        dept = Department.objects.all()
        yos = YearOfStudy.objects.all()
        base_configuration = BaseConfiguration.objects.get(active = True)
        return render(request, 'identity/signup.html', {"base_configuration": base_configuration,
                                                        "yos": yos,
                                                        "depts": dept,
                                                        "invited_user": user_invite.email
                                                        })
    except ObjectDoesNotExist:
        messages.error(request, "The invitation link is invalid or the invitation does not exist.")
        return redirect("signup")

def auth_closed(request):
    return render(request, 'identity/fallback_pages/authentication_closed.html')

def signin_submit(request):
    if request.method == "POST":
        email = request.POST.get("email")
        password = request.POST.get("password")
        user = authenticate(request, email=email, password=password)
        if user is not None:
            verification_flow = verification_mandate(user)
            if verification_flow is None:
                login(request, user)
                return redirect("participant_dashboard")
            else:
                return verification_flow
        messages.error(request, "Invalid email or password.")
    return redirect("signin")

def signup_submit(request):
    # print(request.url)
    if request.method == "POST":

        form = RegisterForm(request.POST)
        if form.is_valid(): 
            user = form.save(commit=False)
            user.set_password(form.cleaned_data.get("password"))
            user.save()

            create_user_profile(user, request.POST.get("user_type"), request.POST)

            handle_invited_user_signup(user)

            verification_flow = verification_mandate(user)

            if verification_flow is None:
                messages.add_message(request, messages.SUCCESS, "User succesfully create, please log in to continue")            
                return redirect("signin")  
            else:
                return verification_flow
        else:
            for field_errors in form.errors.values():
                messages.add_message(request, messages.ERROR, field_errors)
    return redirect("signup")

def logout_user(request):
    logout(request)
    return redirect("signup")

# verification flows

def verify_email_info(request, token):
    token_data = validate_token(token)
    user_id = token_data.get("data", {}).get("user_id") if token_data else None

    if user_id is None: 
        messages.error(request, "Invalid or expired verification link.")
        return redirect("signin")
    
    user = CustomUser.objects.get(id=int(user_id))
    if user.verified: return redirect("participant_dashboard")
    
    if request.method == "POST":
        send_verification_email(user)

    return render(request, 'identity/email_sent.html')

def verify_email(request, token):
    token_data = validate_token(token)
    if token_data is None:
        messages.error(request, "Invalid or expired verification link.")
        return redirect("signin")
    
    user_id = token_data['data']['user_id']
    try:
        user = CustomUser.objects.get(id=user_id)
        if user.verified:
            messages.warning(request, "This email is already verified, please sign in.")
            return redirect("signin")
        
        user.verified = True
        user.save()

        login(request, user)
        messages.success(request, "Email verified successfully. You are now logged in.")
        return redirect("participant_dashboard")
    except ObjectDoesNotExist:
        messages.error(request, "The Verification link is invalid or the user does not exist.")
        return redirect("signin")
    
def voluntaryVerification(request):
    token = send_verification_email(request.user)
    return redirect(reverse("verify_email_info", kwargs={"token": token}))
    

# Forgot Password
class password_reset(SuccessMessageMixin, PasswordResetView):
    template_name = 'identity/forgot_password.html'
    email_template_name = 'identity/email/forgot_password_text.html'
    html_email_template_name = 'identity/email/forgot_password_email.html'
    success_url  = reverse_lazy('passwordresetmailsent')
    extra_email_context = {
        "request_time": timezone.now().strftime("%B %d, %Y, %I:%M %p"),
    }

def passwordResetMailSent(request):
    return render(request, 'identity/forgot_password_email_sent.html')

# Authorization and Permission Management Views

def _permission_scope_rows(request, event):
    allowed_models = {
        "event": (Event, lambda object_id: object_id == event.pk),
        "eventtrack": (
            EventTrack,
            lambda object_id: EventTrack.objects.filter(pk=object_id, event=event).exists(),
        ),
        "eventround": (
            EventRound,
            lambda object_id: EventRound.objects.filter(
                pk=object_id, track__event=event
            ).exists(),
        ),
    }
    rows = []
    for key in request.POST.keys():
        if not key.startswith("perm_"):
            continue
        try:
            permission_code, object_id_text = key[5:].rsplit("_", 1)
            object_id = int(object_id_text)
        except (ValueError, TypeError):
            return None
        model_info = allowed_models.get(request.POST.get(key))
        if model_info is None:
            return None
        model, belongs_to_event = model_info
        if not belongs_to_event(object_id):
            return None
        rows.append((ContentType.objects.get_for_model(model), permission_code, object_id))
    return rows

@login_required
@is_event_creator
def delegate_permission_scope(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    if request.method == "POST":
        permission_collection = []
        user_invite, permitted_user = None, None

        if AccessControl.objects.filter(event=event, user__email=request.POST.get("user_email")).exists() or UserInvitation.objects.filter(event=event, email=request.POST.get("user_email")).exists():
            messages.error(request, f"This user ({request.POST.get('user_email')}) already has access to this event or has a pending invitation. Please visit the <a href='{reverse('manage_access', kwargs={'uuid': uuid, 'event_name': event_name})}' class='text-blue-500 hover:underline'>Manage Access</a> page to modify permissions or resend the invitation.")
            return redirect(reverse('delegate_permission_scope', kwargs={"uuid":uuid, "event_name": event_name}))

        permission_rows = _permission_scope_rows(request, event)
        if permission_rows is None:
            return HttpResponseBadRequest("Permission scope includes an object outside this event.")
        
        try:
            permitted_user = CustomUser.objects.get(email=request.POST.get("user_email"))
        except ObjectDoesNotExist: 
            user_invite = request.POST.get("user_email")

        permitted_user.groups.add(Group.objects.get(name="organizer")) if permitted_user else None
        
        for content_type, permission_code, object_id in permission_rows:
            if permitted_user:
                AccessControl.objects.filter(
                    user=permitted_user,
                    event=event,
                    content_type=content_type,
                    object_id=object_id,
                ).delete()
            permission_collection.append(AccessControl(
                content_type=content_type,
                user=permitted_user,
                code_name=permission_code,
                name=f"CAN {permission_code.upper()}",
                object_id=object_id,
                event=event,
                granted_by=request.user,
            ))
        
        acl_list = AccessControl.objects.bulk_create(permission_collection)
        
        if user_invite != None:
            aclmap = AccessControlMap.objects.create(name=f"Invite for {user_invite}", creator=request.user)
            aclmap.acls.set(acl_list)
            send_onboarding_invitations([user_invite], event, AccessControlMap, aclmap.id, "Event Organizing Member")
            messages.success(request, f"Invitation sent to {user_invite} successfully. User will be confirmed once they accept the invitation.")

        return redirect(reverse('manage_access', kwargs={"uuid":uuid, "event_name": event_name}))

    return render(request, 'identity/permission_scope.html', {"event": event})

@login_required
@is_event_creator
def delegate_permission(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    
    if request.method == "POST":
        permission_collection = []
        permitted_user = get_object_or_404(CustomUser, id=request.POST.get("existing_user_id"))
        
        for key in request.POST.keys():
            if key.startswith("perm"):
                content_type = ContentType.objects.get(model = request.POST.get(key))
                for round in request.POST.getlist("round_access"):
                    round_selected = get_object_or_404(
                        EventRound, id=round, track__event=event
                    )

                    # Delete all previous permission for same round, if any, to avoid duplicates and conflicts
                    AccessControl.objects.filter(user=permitted_user, event=event).exclude(Q(content_type__model="event", code_name__icontains="read") | Q(content_type__model="eventround", code_name__icontains="read") | Q(content_type__model="eventtrack", code_name__icontains="read")).delete()
                    


                    acl = AccessControl(
                        content_type = content_type,
                        user = permitted_user,
                        code_name = key[5:],
                        name = f"CAN {key[5:].replace("_", " ").upper()}",
                        object_id = round_selected.id,
                        event = event,
                        granted_by=request.user,
                    )
                    permission_collection.append(acl)
        AccessControl.objects.bulk_create(permission_collection)
        return redirect(reverse('manage_access', kwargs={"uuid":uuid, "event_name": event_name}))

    return render(request, 'orchestrate/delegate_permissions.html', {"event": event})

@login_required
@is_event_creator
def manage_user_scope(request, uuid, event_name, user_id):
    event = get_object_or_404(Event, uuid=uuid)
    delegate_user = get_object_or_404(CustomUser, id=user_id)

    # Fetch all existing scope AccessControl records for this user on this event
    existing_access = AccessControl.objects.filter(user=delegate_user, event=event)

    if request.method == "POST":
        permission_rows = _permission_scope_rows(request, event)
        if permission_rows is None:
            return HttpResponseBadRequest("Permission scope includes an object outside this event.")
        # Wipe existing scope records for this user+event and rebuild from POST
        permission_collection = [AccessControl(
            content_type=content_type,
            user=delegate_user,
            code_name=permission_code,
            name=f"CAN {permission_code.upper()}",
            object_id=object_id,
            event=event,
            granted_by=request.user,
        ) for content_type, permission_code, object_id in permission_rows]
        existing_access.delete()
        AccessControl.objects.bulk_create(permission_collection)
        return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event_name}))

    # GET: build scope_data dict  {object_id: [code_name, ...], 'event_config': [code_name, ...]}
    scope_data = {}
    for record in existing_access:
        key = record.object_id
        if key not in scope_data:
            scope_data[key] = []
        scope_data[key].append(record.code_name)
    return render(request, 'identity/manage_user_scope.html', {
        "event": event,
        "delegate_user": delegate_user,
        "scope_data": scope_data,
    })

@login_required
@is_event_creator
def manage_permission(request, uuid, event_name, round_id, user_id):
    event = get_object_or_404(Event, uuid=uuid)
    er = get_object_or_404(EventRound, id=round_id, track__event=event)

    # Collect the object IDs we care about: the round itself + each configuration object that
    # belongs to this round, across all module content-types.
    relevant_object_ids = [round_id]
    module_classes = [
        RegistrationConfiguration, JuryPanelConfiguration,
        FileSubmissionManager, AttendanceConfiguration,
    ]
    for cls in module_classes:
        obj = cls.objects.filter(round=er).first()
        if obj:
            relevant_object_ids.append(obj.id)
    # SupportFileConfiguration uses a regular FK (multiple per round)
    # for obj in SupportFileConfiguration.objects.filter(round=er):
    #     relevant_object_ids.append(obj.id)

    accessProvisons = AccessControl.objects.filter(
        user__id=user_id, event=event, object_id = round_id
    )

    if request.method == "POST":
        deletable = accessProvisons.exclude(Q(content_type__model="event", code_name__icontains="read") | Q(content_type__model="eventround", code_name__icontains="read") | Q(content_type__model="eventtrack", code_name__icontains="read"))
        deletable.delete() # Delete all previous permissions for this round, except read permissions, to avoid duplicates and conflicts
        
        permission_collection = []
        for key in request.POST.keys():
            if key.startswith("perm"):
                cont_type = ContentType.objects.get(model = request.POST.get(key))
                acl = AccessControl(
                    content_type = cont_type,
                    user = get_object_or_404(CustomUser, id=user_id),
                    code_name = key[5:],
                    name = f"CAN {key[5:].replace('_', ' ').upper()}",
                    object_id = er.id,
                    event = event,
                    granted_by=request.user,
                )
                # "Create" is considered a higher level permission with respect to an object, therefore we assign the round id to the create acl of modules, so that it can be easily queried and managed as a group, while other permissions are assigned to the specific object id of the module config.
                permission_collection.append(acl)
        AccessControl.objects.bulk_create(permission_collection)
        return redirect(reverse('manage_access', kwargs={"uuid":uuid, "event_name": event_name}))
    
    accessProvisioned = {}
    for key, grp in groupby(accessProvisons.order_by('content_type'), key=lambda x:x.content_type.model):
        cleanGrp = []
        for item in grp:
            cleanGrp.append(item.code_name)
        accessProvisioned[key] = cleanGrp
    delegate_user = get_object_or_404(CustomUser, id=user_id)
    return render(request, 'identity/manage_permissions.html', {"accessProvisoned": accessProvisioned, "event": event, "user": delegate_user, "round": er})

@login_required
@require_POST
@is_event_creator
def revoke_scope(request, uuid, event_name, user_id):
    """Revoke all scope-level AccessControl records for a delegate on this event."""
    event = get_object_or_404(Event, uuid=uuid)
    user = get_object_or_404(CustomUser, id=user_id)
    AccessControl.objects.filter(user=user, event=event).delete()
    # Remove from organizer group if no permissions remain anywhere
    if not AccessControl.objects.filter(user=user).exists():
        user.groups.remove(Group.objects.get(name="organizer"))
    return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event_name}))

@login_required
@require_POST
@is_event_creator
def revoke_round_permission(request, uuid, round_id, user_id):
    event = get_object_or_404(Event, uuid=uuid)
    round_obj = get_object_or_404(EventRound, id=round_id, track__event=event)
    user = get_object_or_404(CustomUser, id=user_id)
    AccessControl.objects.filter(
        user=user, event=event, object_id=round_obj.id
    ).delete()
    # Check if user has any other permissions, if not remove from organizer group
    if not AccessControl.objects.filter(user=user).exists():
        user.groups.remove(Group.objects.get(name="organizer"))
    return redirect(reverse('manage_access', kwargs={"uuid":uuid, "event_name": event.event_name}))

def permission_denied(request):
    return render(request, 'identity/fallback_pages/permission_denied.html')

# End of Authorization and Permission Management Views

# User Invitation Views - Join as Event Organizer
def user_invite(request, token):
    validated_token = validate_token(token, expiration=60*60*24*3) # 3 day expiration for invite tokens
    token_data = validated_token['data'] if validated_token else None

    if token_data is None:
        messages.error(request, "Invalid or expired invitation link.")
        return redirect("signin")
    if UserInvitation.objects.filter(uuid=token_data.get("user_invitation_uuid")).exists():
        return redirect(reverse("invited_signup", kwargs={"invite_token": token}))
    else:
        messages.error(request, "The invitation link is invalid or the invitation does not exist.")
        return redirect("signin")
