from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.http import HttpResponse
from django.http import JsonResponse
from django.core.exceptions import PermissionDenied, ValidationError
from django.views.decorators.http import require_http_methods
from django.db.models import Q
from django.db.models import Prefetch
import re
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from provision.models import Event, EventRound, FileSubmissionConfiguration, SupportFileEventConfiguration
from participate.services.registration import (
    cancel_registration as cancel_registration_service,
    eligibility,
    register_individual as register_individual_service,
)
from participate.services.team_registration import (
    cancel_team_request, change_invite, create_team_request, invite_token,
    resolve_invite, respond_to_invite,
)
from participate.models import AttendanceLog, Registration, RegistrationInvite, RegistrationRequest, RegistrationMember, RoundFileSubmission, SupportFileAcknowledgement
from orchestrate.models import ProgressionState
from identity.policy import can as policy_can
from participate.services.submissions import save_submission


@login_required
@require_http_methods(["GET", "POST"])
def file_submission(request, requirement_id):
    requirement = get_object_or_404(
        FileSubmissionConfiguration.objects.select_related("file_submission_manager__round"), pk=requirement_id,
    )
    if request.method == "GET":
        membership = RegistrationMember.objects.filter(
            round=requirement.file_submission_manager.round, user=request.user,
        ).select_related("registration").first()
        if membership is None:
            raise PermissionDenied
        rows = RoundFileSubmission.objects.filter(
            registration=membership.registration, file_submission_requirement=requirement,
        ).select_related("file")
        return JsonResponse({"submissions": [
            {"id": row.pk, "name": row.file.original_name,
             "download_url": reverse("download_file", kwargs={"file_id": row.file_id})}
            for row in rows
        ]})
    try:
        if request.content_type == "application/json":
            import json
            from provision.fileHelper import create_files
            data = json.loads(request.body or "{}")
            details = data.get("file_details") if isinstance(data, dict) else None
            if not isinstance(details, dict):
                raise ValueError("Select a file to submit.")
            files = create_files(details, request.user)
            file_id = next(iter(files.values())).pk
        else:
            file_id = int(request.POST.get("file_id", ""))
        submission = save_submission(request.user, requirement.pk, file_id)
    except (ValidationError, PermissionDenied, ValueError, TypeError) as exc:
        status = 403 if isinstance(exc, PermissionDenied) else 400
        return JsonResponse({"error": str(exc)}, status=status)
    return JsonResponse({"id": submission.pk, "status": "submitted"}, status=201)


@login_required(login_url="signup")
def dashboard(request):
    registrations = Registration.objects.filter(
        Q(registrar=request.user) | Q(members__user=request.user),
    ).select_related("round__track__event", "team").prefetch_related(
        Prefetch("progression_states", queryset=ProgressionState.objects.filter(
            round__results_published_at__isnull=False,
        ).select_related("round"), to_attr="published_progression_states"),
    ).distinct().order_by("-timestamp")
    for registration in registrations:
        registration.published_result = next(iter(registration.published_progression_states), None)
    team_requests = list(RegistrationRequest.objects.filter(
        leader=request.user,
    ).select_related("round__track__event").prefetch_related("invites").order_by("-created_at"))
    invites = list(RegistrationInvite.objects.filter(
        Q(user=request.user) | Q(email__iexact=request.user.email),
        status=RegistrationInvite.Status.INVITED,
        request__status=RegistrationRequest.Status.PENDING,
    ).select_related("request__leader", "request__round__track__event"))
    for invite in invites:
        invite.accept_url = reverse("respond_registration_invite", kwargs={"token": invite_token(invite)})
    attendance_logs = list(AttendanceLog.objects.filter(
        user=request.user, registration__in=registrations,
    ).select_related("attendance_configuration__round__track__event").order_by("-check_in"))
    return render(request, "participate/dashboard.html", {
        "registrations": registrations, "team_requests": team_requests, "invites": invites,
        "attendance_logs": attendance_logs,
        "dashboard_counts": {
            "registrations": len(registrations),
            "pending_team_requests": sum(item.status == RegistrationRequest.Status.PENDING for item in team_requests),
            "invitations": len(invites),
            "attendance": len(attendance_logs),
        },
    })


@login_required(login_url="signup")
def registrations_page(request):
    registrations = Registration.objects.filter(
        Q(registrar=request.user) | Q(members__user=request.user),
    ).select_related("round__track__event", "team").distinct().order_by("-timestamp")
    return render(request, "participate/registrations.html", {"registrations": registrations})


@login_required(login_url="signup")
def teams_page(request):
    team_requests = RegistrationRequest.objects.filter(leader=request.user).select_related(
        "round__track__event",
    ).prefetch_related("invites").order_by("-created_at")
    invites = RegistrationInvite.objects.filter(
        Q(user=request.user) | Q(email__iexact=request.user.email),
        status=RegistrationInvite.Status.INVITED,
        request__status=RegistrationRequest.Status.PENDING,
    ).select_related("request__leader", "request__round__track__event")
    for invite in invites:
        invite.accept_url = reverse("respond_registration_invite", kwargs={"token": invite_token(invite)})
    return render(request, "participate/teams.html", {"team_requests": team_requests, "invites": invites})


def event_discovery(request):
    today = timezone.localdate()
    events = Event.objects.filter(status="PUBLISHED", event_start__date__gte=today)
    query = request.GET.get("q", "").strip()
    tag = request.GET.get("tag", "").strip()
    date_from = parse_date(request.GET.get("date_from", ""))
    date_to = parse_date(request.GET.get("date_to", ""))
    if query:
        events = events.filter(Q(event_name__icontains=query) | Q(event_short_description__icontains=query))
    if tag:
        events = events.filter(event_tags__iregex=rf"(^|,\s*){re.escape(tag)}(\s*,|$)")
    if date_from:
        events = events.filter(event_end__date__gte=date_from)
    if date_to:
        events = events.filter(event_start__date__lte=date_to)
    return render(request, "participate/event_discovery.html", {
        "events": events.order_by("event_start"), "query": query, "tag": tag,
        "date_from": request.GET.get("date_from", ""), "date_to": request.GET.get("date_to", ""),
    })


def _registration_state(round_obj, now, user):
    config = getattr(round_obj, "registrationconfiguration", None)
    if config is None or config.registration_start >= config.registration_end:
        return False, "Registration is not set up for this round."
    if now < config.registration_start:
        return False, f"Registration opens {timezone.localtime(config.registration_start).strftime('%b %d, %Y at %I:%M %p %Z')}."
    if now >= config.registration_end:
        return False, "Registration is closed for this round."
    if config.max_participants is not None and Registration.objects.filter(round=round_obj).count() >= config.max_participants:
        return False, "Registration is full."
    if not user.is_authenticated:
        return False, "Sign in to check your registration eligibility."
    result = eligibility(user, round_obj)
    return result.allowed, result.reason


def event_detail(request, uuid, event_name):
    event = get_object_or_404(
        Event.objects.prefetch_related("tracks__rounds__registrationconfiguration"),
        uuid=uuid, event_name=event_name, status="PUBLISHED",
    )
    now = timezone.now()
    rounds = []
    for track in event.tracks.all():
        for round_obj in track.rounds.all():
            available, reason = _registration_state(round_obj, now, request.user)
            config = getattr(round_obj, "registrationconfiguration", None)
            requirements = SupportFileEventConfiguration.objects.filter(round=round_obj).select_related("file__file")
            for requirement in requirements:
                requirement.acknowledged = request.user.is_authenticated and SupportFileAcknowledgement.objects.filter(
                    support_file_requirement=requirement, user=request.user, acknowledged=True,
                ).exists()
            is_registered = request.user.is_authenticated and RegistrationMember.objects.filter(
                round=round_obj, user=request.user,
            ).exists()
            rounds.append({
                "round": round_obj,
                "registration_available": available,
                "registration_message": reason,
                "team_configuration": getattr(config, "team_configuration", None),
                "support_requirements": requirements,
                "is_registered": is_registered,
                "can_manage_support": request.user.is_authenticated and policy_can(
                    request.user, "create_support_file_config", event, round_obj,
                ),
            })
    return render(request, "participate/event_detail.html", {"event": event, "rounds": rounds})


@login_required(login_url="signup")
@require_POST
def register_individual(request, round_id):
    round_obj = get_object_or_404(
        EventRound.objects.select_related("track__event"),
        pk=round_id, track__event__status="PUBLISHED",
    )
    result = register_individual_service(request.user, round_obj.pk)
    if not result.allowed:
        return render(request, "participate/action_error.html", {"message": result.reason}, status=409)
    return render(request, "participate/registration_confirmed.html", {
        "event": round_obj.track.event, "round": round_obj,
    }, status=201)


@login_required(login_url="signup")
@require_POST
def create_team_registration_request(request, round_id):
    round_obj = get_object_or_404(
        EventRound.objects.select_related("track__event"),
        pk=round_id, track__event__status="PUBLISHED",
    )
    raw_emails = request.POST.get("member_emails", "")
    member_emails = [value for line in raw_emails.splitlines() for value in line.split(",")]
    result = create_team_request(request.user, round_obj, request.POST.get("team_name", ""), member_emails)
    if not result.allowed:
        return render(request, "participate/action_error.html", {"message": result.reason}, status=400)
    invites = result.request.invites.all()
    invite_links = [(invite.email, invite_token(invite)) for invite in invites]
    return render(request, "participate/team_request_created.html", {
        "team_request": result.request, "invite_links": invite_links,
        "message": result.reason,
    }, status=201)


@login_required(login_url="signup")
def participant_submissions(request, round_id):
    round_obj = get_object_or_404(EventRound.objects.select_related("track__event"), pk=round_id)
    membership = RegistrationMember.objects.filter(round=round_obj, user=request.user).select_related("registration").first()
    if membership is None:
        raise PermissionDenied
    requirements = FileSubmissionConfiguration.objects.filter(
        file_submission_manager__round=round_obj,
    ).select_related("file_submission_manager").order_by("pk")
    submitted = {
        row.file_submission_requirement_id: row
        for row in RoundFileSubmission.objects.filter(
            registration=membership.registration,
            file_submission_requirement__in=requirements,
        ).select_related("file")
    }
    for requirement in requirements:
        requirement.submission = submitted.get(requirement.pk)
    return render(request, "participate/submissions.html", {
        "round": round_obj,
        "event": round_obj.track.event,
        "requirements": requirements,
    })


@login_required(login_url="signup")
@require_POST
def cancel_team_registration_request(request, request_id):
    result = cancel_team_request(request.user, request_id)
    return HttpResponse(result.reason, status=200 if result.allowed else 404)


@login_required(login_url="signup")
@require_POST
def cancel_participant_registration(request, registration_id):
    registration = get_object_or_404(
        Registration.objects.filter(Q(registrar=request.user) | Q(members__user=request.user)).distinct(),
        pk=registration_id,
    )
    result = cancel_registration_service(request.user, registration)
    if not result.allowed:
        return HttpResponse(result.reason, status=403)
    return HttpResponse(result.reason, status=302, headers={"Location": reverse("participant_dashboard")})


@login_required(login_url="signup")
@require_POST
def update_team_registration_invite(request, request_id, invite_id):
    revoke = request.POST.get("action") == "revoke"
    result = change_invite(request.user, request_id, invite_id, revoke=revoke)
    return HttpResponse(result.reason, status=200 if result.allowed else 404)


@login_required(login_url="signup")
def respond_registration_invite(request, token):
    if request.method == "GET":
        try:
            invite = resolve_invite(token, request.user)
        except PermissionError as exc:
            return HttpResponse(str(exc), status=403)
        except ValueError as exc:
            return HttpResponse(str(exc), status=400)
        return render(request, "participate/respond_invite.html", {"invite": invite})
    if request.method != "POST":
        return HttpResponse(status=405)
    result = respond_to_invite(token, request.user, accept=request.POST.get("action") == "accept")
    if not result.allowed:
        return HttpResponse(result.reason, status=409)
    if result.converted:
        return render(request, "participate/team_registration_confirmed.html", {
            "request_obj": result.request, "registration": result.request.registration,
            "reason": result.reason,
        }, status=201)
    return render(request, "participate/invite_response.html", {
        "request_obj": result.request, "reason": result.reason,
    }, status=200)
