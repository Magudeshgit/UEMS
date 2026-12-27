from django.shortcuts import render, redirect
from django.urls import reverse, reverse_lazy
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import Group
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.views import PasswordResetView
from django.template.loader import render_to_string
from identity.notifications import notify
from identity.access_services import record_access_change
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest
from django.contrib.messages.views import SuccessMessageMixin
from django.views.decorators.http import require_POST, require_http_methods
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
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


@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    if request.method == "POST":
        request.user.first_name = request.POST.get("first_name", "").strip()[:150]
        request.user.last_name = request.POST.get("last_name", "").strip()[:150]
        request.user.contact = request.POST.get("contact", "").strip()[:10]
        gender = request.POST.get("gender", "")
        if gender not in {choice[0] for choice in CustomUser.gender_choice}:
            return render(request, "identity/profile.html", {"error": "Choose a valid gender option."}, status=400)
        request.user.gender = gender
        request.user.save(update_fields=["first_name", "last_name", "contact", "gender"])
        return redirect("identity_profile")
    return render(request, "identity/profile.html")

def signin(request):
    base_configuration = BaseConfiguration.objects.filter(active=True).first()
    if base_configuration is None:
        return redirect("auth_closed")
    return render(request, 'identity/signin.html', {"base_configuration": base_configuration})
def signup(request):
    base_configuration = BaseConfiguration.objects.filter(active=True).first()
    if base_configuration is None:
        return redirect("auth_closed")
    yos = YearOfStudy.objects.all()
    dept = Department.objects.all()
    return render(request, 'identity/signup.html', {"base_configuration": base_configuration,
                                                    "yos": yos,
                                                    "depts": dept
                                                    })

def invited_signup(request, invite_token):
    # Invite token is a signed token containing the user_invitation_id, which can be used to fetch the invitation details and pre-fill the signup form. This ensures that only the intended recipient can use the invite link, and also allows us to track whether an invitation has been accepted or not.
    validated_token = validate_token(invite_token, expiration=60*60*24*7, expected_purpose="invite") # 7 day expiration for invite tokens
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
        base_configuration = BaseConfiguration.objects.filter(active=True).first()
        if base_configuration is None:
            return redirect("auth_closed")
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
    if not BaseConfiguration.objects.filter(active=True).exists():
        return redirect("auth_closed")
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
    if not BaseConfiguration.objects.filter(active=True).exists():
        return redirect("auth_closed")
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
    token_data = validate_token(token, expected_purpose="verification")
    user_id = token_data.get("data", {}).get("user_id") if token_data else None

    if user_id is None: 
        messages.error(request, "Invalid or expired verification link.")
        return redirect("signin")
    
    user = CustomUser.objects.filter(id=int(user_id)).first()
    if user is None:
        messages.error(request, "Invalid or expired verification link.")
        return redirect("signin")
    if user.verified: return redirect("participant_dashboard")
    
    if request.method == "POST":
        send_verification_email(user)

    return render(request, 'identity/email_sent.html')

def verify_email(request, token):
    token_data = validate_token(token, expected_purpose="verification")
    if token_data is None:
        messages.error(request, "Invalid or expired verification link.")
        return redirect("signin")
    
    user_id = token_data.get('data', {}).get('user_id')
    if user_id is None:
        messages.error(request, "Invalid or expired verification link.")
        return redirect("signin")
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
class QueuedPasswordResetForm(PasswordResetForm):
    def send_mail(
        self, subject_template_name, email_template_name, context, from_email,
        to_email, html_email_template_name=None,
    ):
        subject = "".join(render_to_string(subject_template_name, context).splitlines())
        body = render_to_string(email_template_name, context)
        template = html_email_template_name or email_template_name
        user = context.get("user")
        serializable = {
            "subject": subject,
            "text": body,
            "protocol": context.get("protocol", ""),
            "domain": context.get("domain", ""),
            "site_name": context.get("site_name", ""),
            "uid": context.get("uid", ""),
            "token": context.get("token", ""),
            "request_time": context.get("request_time", ""),
            "email": to_email,
            "UserEmail": to_email,
        }
        dedupe_key = f"password-reset:{to_email}:{context.get('token', '')}"
        notify(user or to_email, template, serializable, dedupe_key)


class password_reset(SuccessMessageMixin, PasswordResetView):
    form_class = QueuedPasswordResetForm
    template_name = 'identity/forgot_password.html'
    email_template_name = 'identity/email/forgot_password_text.html'
    html_email_template_name = 'identity/email/forgot_password_email.html'
    success_url = reverse_lazy('passwordresetmailsent')
    extra_email_context = {
        "request_time": timezone.now().strftime("%B %d, %Y, %I:%M %p"),
    }

def passwordResetMailSent(request):
    return render(request, 'identity/forgot_password_email_sent.html')

# Authorization and Permission Management Views

def _permission_scope_rows(request, event):
    from identity.policy import PERMISSION_CODES, expected_model_for_code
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
    seen = set()
    for key in request.POST.keys():
        if not key.startswith("perm_"):
            continue
        try:
            permission_code, object_id_text = key[5:].rsplit("_", 1)
            object_id = int(object_id_text)
        except (ValueError, TypeError):
            return None
        model_name = request.POST.get(key)
        model_info = allowed_models.get(model_name)
        if model_info is None:
            return None
        if permission_code not in PERMISSION_CODES or expected_model_for_code(permission_code) != model_name:
            return None
        model, belongs_to_event = model_info
        if not belongs_to_event(object_id):
            return None
        dedupe_key = (model_name, permission_code, object_id)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        rows.append((ContentType.objects.get_for_model(model), permission_code, object_id))
    return rows


def _content_types_for_models(model_names):
    return list(ContentType.objects.filter(model__in=model_names))


@login_required
@is_event_creator
def delegate_permission_scope(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    if request.method == "POST":
        user_email = (request.POST.get("user_email") or "").strip()
        if not user_email:
            messages.error(request, "Please provide a user email address.")
            return redirect(reverse('delegate_permission_scope', kwargs={"uuid": uuid, "event_name": event_name}))

        if AccessControl.objects.filter(event=event, user__email=user_email).exists() or UserInvitation.objects.filter(event=event, email=user_email).exists():
            messages.error(request, f"This user ({user_email}) already has access to this event or has a pending invitation. Please visit the <a href='{reverse('manage_access', kwargs={'uuid': uuid, 'event_name': event_name})}' class='text-blue-500 hover:underline'>Manage Access</a> page to modify permissions or resend the invitation.")
            return redirect(reverse('delegate_permission_scope', kwargs={"uuid": uuid, "event_name": event_name}))

        permission_rows = _permission_scope_rows(request, event)
        if permission_rows is None:
            return HttpResponseBadRequest("Permission scope includes an object outside this event.")

        with transaction.atomic():
            permitted_user = CustomUser.objects.filter(email=user_email).first()
            user_invite = None if permitted_user else user_email
            if permitted_user:
                organizer_group, _ = Group.objects.get_or_create(name="organizer")
                permitted_user.groups.add(organizer_group)

            seen_scopes = set()
            for content_type, _permission_code, object_id in permission_rows:
                scope_key = (content_type.pk, object_id)
                if permitted_user and scope_key not in seen_scopes:
                    seen_scopes.add(scope_key)
                    AccessControl.objects.filter(
                        user=permitted_user,
                        event=event,
                        content_type=content_type,
                        object_id=object_id,
                    ).delete()
            permission_collection = [
                AccessControl(
                    content_type=content_type,
                    user=permitted_user,
                    code_name=permission_code,
                    name=f"CAN {permission_code.upper()}",
                    object_id=object_id,
                    event=event,
                    granted_by=request.user,
                )
                for content_type, permission_code, object_id in permission_rows
            ]
            acl_list = AccessControl.objects.bulk_create(permission_collection)

            if user_invite is not None:
                aclmap = AccessControlMap.objects.create(name=f"Invite for {user_invite}", creator=request.user)
                aclmap.acls.set(acl_list)
                send_onboarding_invitations([user_invite], event, AccessControlMap, aclmap.id, "Event Organizing Member")
                messages.success(request, f"Invitation sent to {user_invite} successfully. User will be confirmed once they accept the invitation.")

        record_access_change(
            request.user, event, permitted_user or user_email,
            "access.grant" if permitted_user else "access.invite",
            grant_count=len(permission_rows),
        )

        return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event_name}))

    return render(request, 'identity/permission_scope.html', {"event": event})

@login_required
@is_event_creator
def delegate_permission(request, uuid, event_name):
    from identity.policy import (
        EVENT_SCOPED_MODULE_MODELS,
        EVENT_SCOPED_MODULE_SUFFIXES,
        PERMISSION_CODES,
        ROUND_SCOPED_MODULE_MODELS,
        expected_model_for_code,
        permission_suffix,
    )
    event = get_object_or_404(Event, uuid=uuid)
    
    if request.method == "POST":
        permitted_user = get_object_or_404(CustomUser, id=request.POST.get("existing_user_id"))
        selected_rounds = [
            get_object_or_404(EventRound, id=round_id, track__event=event)
            for round_id in dict.fromkeys(request.POST.getlist("round_access"))
        ]
        selected_round_ids = [round_obj.pk for round_obj in selected_rounds]
        selected_track_ids = list({round_obj.track_id for round_obj in selected_rounds})

        permission_collection = []
        seen_grants = set()
        submitted_event_module_cts = set()
        submitted_event_core_ct = None
        submitted_track_ct = None
        submitted_round_core_ct = None
        for key in request.POST.keys():
            if not key.startswith("perm_"):
                continue
            code = key[5:]
            model_name = request.POST.get(key)
            if code not in PERMISSION_CODES or expected_model_for_code(code) != model_name:
                return HttpResponseBadRequest("Unknown permission code or scope.")
            content_type = ContentType.objects.filter(model=model_name).first()
            if content_type is None:
                return HttpResponseBadRequest("Unknown permission scope.")
            suffix = permission_suffix(code)
            if model_name == "event":
                targets = [event.pk]
                submitted_event_core_ct = content_type
            elif model_name == "eventtrack":
                targets = selected_track_ids
                submitted_track_ct = content_type
            elif model_name == "eventround" and not suffix.endswith("_report"):
                targets = selected_round_ids
                submitted_round_core_ct = content_type
            elif suffix in EVENT_SCOPED_MODULE_SUFFIXES:
                targets = [event.pk]
                submitted_event_module_cts.add(content_type)
            else:
                targets = selected_round_ids
            for target_id in targets:
                grant_key = (content_type.pk, target_id, code)
                if grant_key in seen_grants:
                    continue
                seen_grants.add(grant_key)
                permission_collection.append(AccessControl(
                    content_type=content_type,
                    user=permitted_user,
                    code_name=code,
                    name=f"CAN {code.replace('_', ' ').upper()}",
                    object_id=target_id,
                    event=event,
                    granted_by=request.user,
                ))

        with transaction.atomic():
            delete_filter = Q()
            if selected_round_ids:
                round_cts = _content_types_for_models(ROUND_SCOPED_MODULE_MODELS)
                delete_filter |= Q(content_type__in=round_cts, object_id__in=selected_round_ids)
                if submitted_round_core_ct is not None:
                    delete_filter |= Q(content_type=submitted_round_core_ct, object_id__in=selected_round_ids)
                if submitted_track_ct is not None:
                    delete_filter |= Q(content_type=submitted_track_ct, object_id__in=selected_track_ids)
                if submitted_event_core_ct is not None:
                    delete_filter |= Q(content_type=submitted_event_core_ct, object_id=event.pk)
            if submitted_event_module_cts:
                delete_filter |= Q(content_type__in=list(submitted_event_module_cts), object_id=event.pk)
            elif selected_round_ids:
                event_module_cts = _content_types_for_models(EVENT_SCOPED_MODULE_MODELS)
                delete_filter |= Q(content_type__in=event_module_cts, object_id=event.pk)
            if delete_filter:
                AccessControl.objects.filter(user=permitted_user, event=event).filter(delete_filter).delete()
            if permission_collection:
                AccessControl.objects.bulk_create(permission_collection)
        record_access_change(request.user, event, permitted_user, "access.update", grant_count=len(permission_collection))
        return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event_name}))

    return render(request, 'orchestrate/delegate_permissions.html', {"event": event})

@login_required
@is_event_creator
def manage_user_scope(request, uuid, event_name, user_id):
    event = get_object_or_404(Event, uuid=uuid)
    delegate_user = get_object_or_404(CustomUser, id=user_id)

    core_cts = _content_types_for_models(("event", "eventtrack", "eventround"))
    existing_access = AccessControl.objects.filter(user=delegate_user, event=event, content_type__in=core_cts)

    if request.method == "POST":
        permission_rows = _permission_scope_rows(request, event)
        if permission_rows is None:
            return HttpResponseBadRequest("Permission scope includes an object outside this event.")
        permission_collection = [AccessControl(
            content_type=content_type,
            user=delegate_user,
            code_name=permission_code,
            name=f"CAN {permission_code.upper()}",
            object_id=object_id,
            event=event,
            granted_by=request.user,
        ) for content_type, permission_code, object_id in permission_rows]
        with transaction.atomic():
            existing_access.delete()
            AccessControl.objects.bulk_create(permission_collection)
        record_access_change(request.user, event, delegate_user, "access.update", grant_count=len(permission_collection))
        return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event_name}))

    # GET: build scope_data dict keyed by object_id per model (use event/track/round model-specific lookup to avoid PK collisions)
    scope_data = {}
    scope_by_model = {"event": {}, "eventtrack": {}, "eventround": {}}
    for record in existing_access.select_related("content_type"):
        model_name = record.content_type.model
        scope_by_model.setdefault(model_name, {}).setdefault(record.object_id, []).append(record.code_name)
        scope_data.setdefault(record.object_id, []).append(record.code_name)
    return render(request, 'identity/manage_user_scope.html', {
        "event": event,
        "delegate_user": delegate_user,
        "scope_data": scope_data,
        "scope_by_model": scope_by_model,
    })

@login_required
@is_event_creator
def manage_permission(request, uuid, event_name, round_id, user_id):
    from identity.policy import (
        EVENT_SCOPED_MODULE_MODELS,
        EVENT_SCOPED_MODULE_SUFFIXES,
        PERMISSION_CODES,
        ROUND_SCOPED_MODULE_MODELS,
        expected_model_for_code,
        permission_suffix,
    )
    event = get_object_or_404(Event, uuid=uuid)
    er = get_object_or_404(EventRound, id=round_id, track__event=event)
    delegate_user = get_object_or_404(CustomUser, id=user_id)

    round_module_cts = _content_types_for_models(ROUND_SCOPED_MODULE_MODELS)
    event_module_cts = _content_types_for_models(EVENT_SCOPED_MODULE_MODELS)
    managed_filter = (
        Q(content_type__in=round_module_cts, object_id=er.pk)
        | Q(content_type__in=event_module_cts, object_id=event.pk)
    )
    accessProvisons = AccessControl.objects.filter(
        user=delegate_user, event=event
    ).filter(managed_filter).select_related("content_type")

    if request.method == "POST":
        permission_collection = []
        seen_grants = set()
        for key in request.POST.keys():
            if not key.startswith("perm_"):
                continue
            code = key[5:]
            model_name = request.POST.get(key)
            if code not in PERMISSION_CODES or expected_model_for_code(code) != model_name:
                return HttpResponseBadRequest("Unknown permission code or scope.")
            cont_type = ContentType.objects.filter(model=model_name).first()
            if cont_type is None:
                return HttpResponseBadRequest("Unknown permission scope.")
            target_id = event.pk if permission_suffix(code) in EVENT_SCOPED_MODULE_SUFFIXES else er.pk
            grant_key = (cont_type.pk, target_id, code)
            if grant_key in seen_grants:
                continue
            seen_grants.add(grant_key)
            permission_collection.append(AccessControl(
                content_type=cont_type,
                user=delegate_user,
                code_name=code,
                name=f"CAN {code.replace('_', ' ').upper()}",
                object_id=target_id,
                event=event,
                granted_by=request.user,
            ))
        with transaction.atomic():
            accessProvisons.delete()
            if permission_collection:
                AccessControl.objects.bulk_create(permission_collection)
        record_access_change(request.user, event, delegate_user, "access.update", grant_count=len(permission_collection))
        return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event_name}))
    
    accessProvisioned = {}
    for key, grp in groupby(accessProvisons.order_by('content_type'), key=lambda x: x.content_type.model):
        accessProvisioned[key] = [item.code_name for item in grp]
    return render(request, 'identity/manage_permissions.html', {"accessProvisoned": accessProvisioned, "event": event, "user": delegate_user, "round": er})

@login_required
@require_POST
@is_event_creator
def revoke_scope(request, uuid, event_name, user_id):
    """Revoke all scope-level AccessControl records for a delegate on this event."""
    event = get_object_or_404(Event, uuid=uuid)
    user = get_object_or_404(CustomUser, id=user_id)
    deleted_count, _ = AccessControl.objects.filter(user=user, event=event).delete()
    record_access_change(request.user, event, user, "access.revoke", grant_count=-deleted_count)
    # Remove from organizer group if no permissions remain anywhere
    if not AccessControl.objects.filter(user=user).exists():
        organizer_group = Group.objects.filter(name="organizer").first()
        if organizer_group:
            user.groups.remove(organizer_group)
    return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event_name}))

@login_required
@require_POST
@is_event_creator
def revoke_round_permission(request, uuid, round_id, user_id):
    from identity.policy import ROUND_SCOPED_MODELS
    event = get_object_or_404(Event, uuid=uuid)
    round_obj = get_object_or_404(EventRound, id=round_id, track__event=event)
    user = get_object_or_404(CustomUser, id=user_id)
    round_cts = _content_types_for_models(ROUND_SCOPED_MODELS)
    deleted_count, _ = AccessControl.objects.filter(
        user=user, event=event, content_type__in=round_cts, object_id=round_obj.id
    ).delete()
    record_access_change(request.user, event, user, "access.revoke_round", grant_count=-deleted_count)
    # Check if user has any other permissions, if not remove from organizer group
    if not AccessControl.objects.filter(user=user).exists():
        organizer_group = Group.objects.filter(name="organizer").first()
        if organizer_group:
            user.groups.remove(organizer_group)
    return redirect(reverse('manage_access', kwargs={"uuid": uuid, "event_name": event.event_name}))

def permission_denied(request):
    return render(request, 'identity/fallback_pages/permission_denied.html')

# End of Authorization and Permission Management Views

# User Invitation Views - Join as Event Organizer
def user_invite(request, token):
    validated_token = validate_token(token, expiration=60*60*24*7, expected_purpose="invite") # 7 day expiration for invite tokens
    token_data = validated_token['data'] if validated_token else None

    if token_data is None:
        messages.error(request, "Invalid or expired invitation link.")
        return redirect("signin")
    if UserInvitation.objects.filter(uuid=token_data.get("user_invitation_uuid")).exists():
        return redirect(reverse("invited_signup", kwargs={"invite_token": token}))
    else:
        messages.error(request, "The invitation link is invalid or the invitation does not exist.")
        return redirect("signin")
