from django.contrib.auth.decorators import login_required
from django import forms
from django.views.decorators.http import require_POST
from django.http import HttpResponse
from django.http import JsonResponse
from django.core.exceptions import PermissionDenied, ValidationError
from django.views.decorators.http import require_http_methods
from django.db.models import Q
from django.db.models import Prefetch
import re
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from provision.models import (
    AttendanceConfiguration, Event, EventRound, FileSubmissionConfiguration,
    SupportFileEventConfiguration,
)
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


POSTER_FALLBACKS = {
    "robotics": ("Robotics", "/static/images/demo-posters/robotics.svg"),
    "arts": ("Arts & culture", "/static/images/demo-posters/arts.svg"),
    "innovation": ("Innovation", "/static/images/demo-posters/innovation.svg"),
    "community": ("Community", "/static/images/demo-posters/community.svg"),
}


def _event_presentation(event):
    tags = event.get_event_tags()
    joined = " ".join(tags).casefold()
    if any(word in joined for word in ("robot", "tech", "science", "engineering", "code")):
        key = "robotics"
    elif any(word in joined for word in ("art", "music", "culture", "dance", "film")):
        key = "arts"
    elif any(word in joined for word in ("business", "startup", "innovation", "entrepreneur")):
        key = "innovation"
    else:
        key = "community"
    category, fallback_url = POSTER_FALLBACKS[key]
    poster_url = fallback_url
    if event.poster_id and event.poster.public_viewable and event.poster.presence_verified:
        try:
            poster_url = event.poster.get_public_url()
        except (PermissionError, ValueError):
            pass
    event.category = category
    event.poster_url = poster_url
    event.poster_alt = f"{category} event artwork for {event.event_name}"
    event.detail_url = reverse("event_detail", kwargs={"uuid": event.uuid, "event_name": event.event_name})
    return event


def landing(request):
    if request.user.is_authenticated:
        return redirect("participant_dashboard")
    events = list(Event.objects.filter(
        status="PUBLISHED", event_end__gte=timezone.now(),
    ).order_by("event_start")[:6])
    for event in events:
        _event_presentation(event)
    return render(request, "participate/landing.html", {"events": events})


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
    now = timezone.now()
    round_ids = {registration.round_id for registration in registrations}
    next_step = None
    if invites:
        invite = invites[0]
        next_step = {
            "kind": "invite", "title": f"Review your invitation to {invite.request.team_name}",
            "detail": invite.request.round.track.event.event_name, "url": invite.accept_url,
            "action": "Review invitation",
        }
    if next_step is None and registrations and round_ids:
        requirements = list(FileSubmissionConfiguration.objects.filter(
            file_submission_manager__round_id__in=round_ids,
            upload_window_start__lte=now, upload_window_end__gt=now,
        ).select_related("file_submission_manager__round__track__event"))
        existing_submissions = set(RoundFileSubmission.objects.filter(
            registration_id__in=[item.pk for item in registrations],
            file_submission_requirement_id__in=[item.pk for item in requirements],
        ).values_list("registration_id", "file_submission_requirement_id")) if requirements else set()
        pending_uploads = [
            (registration, requirement)
            for registration in registrations for requirement in requirements
            if registration.round_id == requirement.file_submission_manager.round_id
            and (registration.pk, requirement.pk) not in existing_submissions
        ]
        if pending_uploads:
            registration, requirement = pending_uploads[0]
            next_step = {
                "kind": "upload", "title": f"Submit {requirement.file_name}",
                "detail": registration.round.track.event.event_name,
                "url": reverse("participant_submissions", kwargs={"round_id": registration.round_id}),
                "action": "Upload submission",
            }
    if next_step is None and registrations and round_ids:
        attended_ids = {item.attendance_configuration_id for item in attendance_logs}
        attendance_due = AttendanceConfiguration.objects.filter(
            round_id__in=round_ids, attendance_window_start__lte=now,
            attendance_window_close__gte=now,
        ).exclude(pk__in=attended_ids).select_related("round__track__event").order_by("attendance_window_start")
        attendance = attendance_due.first()
        if attendance:
            next_step = {
                "kind": "attendance", "title": f"Attend {attendance.round.round_name}",
                "detail": f"Check in with the event organizer at {attendance.round.track.event.event_name}.",
                "url": reverse("event_detail", kwargs={"uuid": attendance.round.track.event.uuid,
                                                         "event_name": attendance.round.track.event.event_name}),
                "action": "View event details",
            }
    if next_step is None:
        published_results = [
            (registration, result)
            for registration in registrations
            for result in getattr(registration, "published_progression_states", [])
        ]
        if published_results:
            registration, result = published_results[0]
            next_step = {
                "kind": "result", "title": f"Your {result.get_status_display().lower()} result is ready",
                "detail": registration.round.track.event.event_name,
                "url": reverse("participant_results", kwargs={"round_id": registration.round_id}),
                "action": "View event results",
            }
    if next_step is None:
        next_step = {
            "kind": "discover", "title": "Find an event to join",
            "detail": "Browse published events that are coming up.",
            "url": reverse("event_discovery"), "action": "Explore events",
        }
    return render(request, "participate/dashboard.html", {
        "registrations": registrations, "team_requests": team_requests, "invites": invites,
        "attendance_logs": attendance_logs,
        "next_step": next_step,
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
    category = request.GET.get("category", "").strip()
    if query:
        events = events.filter(Q(event_name__icontains=query) | Q(event_short_description__icontains=query))
    if tag:
        events = events.filter(event_tags__iregex=rf"(^|,\s*){re.escape(tag)}(\s*,|$)")
    if date_from:
        events = events.filter(event_end__date__gte=date_from)
    if date_to:
        events = events.filter(event_start__date__lte=date_to)
    if category:
        events = events.filter(event_tags__iregex=rf"(^|,\s*){re.escape(category)}(\s*,|$)")
    event_list = list(events.order_by("event_start"))
    for event in event_list:
        _event_presentation(event)
    categories = sorted({tag for event in Event.objects.filter(status="PUBLISHED").only("event_tags")
                         for tag in event.get_event_tags()})
    return render(request, "participate/event_discovery.html", {
        "events": event_list, "query": query, "tag": tag, "category": category,
        "categories": categories,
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
        Event.objects.prefetch_related("tracks__rounds__registrationconfiguration__team_configuration"),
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
            if round_obj.round_end < now:
                timeline_state = "complete"
            elif round_obj.round_start <= now:
                timeline_state = "current"
            else:
                timeline_state = "upcoming"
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
                "timeline_state": timeline_state,
                "registration_sign_in_required": (
                    not request.user.is_authenticated
                    and reason == "Sign in to check your registration eligibility."
                ),
                "registration_url": reverse(
                    "create_team_registration_request" if getattr(config, "team_configuration", None)
                    else "registration_start",
                    kwargs={"round_id": round_obj.pk},
                ),
            })
    _event_presentation(event)
    primary_registration = next((item for item in rounds if item["registration_available"] and not item["is_registered"]), None)
    if primary_registration is None:
        primary_registration = next((item for item in rounds if item["registration_sign_in_required"]), None)
    if primary_registration is None:
        primary_registration = next((item for item in rounds if item["registration_available"]), None)
    if primary_registration is None and rounds:
        primary_registration = rounds[0]
    return render(request, "participate/event_detail.html", {
        "event": event, "rounds": rounds, "primary_registration": primary_registration,
    })


class TeamRegistrationForm(forms.Form):
    team_name = forms.CharField(
        max_length=255, label="Team name",
        widget=forms.TextInput(attrs={"class": "min-h-11 w-full rounded-uems-input border border-slate-300 px-3"}),
    )
    member_emails = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3, "class": "w-full rounded-uems-input border border-slate-300 px-3 py-2"}),
        label="Teammate email addresses",
        help_text="Enter one email per line or separate them with commas.",
    )

    def clean_member_emails(self):
        raw = self.cleaned_data["member_emails"]
        emails = [part.strip() for line in raw.splitlines() for part in line.split(",") if part.strip()]
        field = forms.EmailField()
        for email in emails:
            field.clean(email)
        return emails


@login_required(login_url="signin")
@require_http_methods(["GET", "POST"])
def registration_start(request, round_id):
    round_obj = get_object_or_404(
        EventRound.objects.select_related("track__event", "registrationconfiguration__team_configuration"),
        pk=round_id, track__event__status="PUBLISHED",
    )
    available, reason = _registration_state(round_obj, timezone.now(), request.user)
    config = getattr(round_obj, "registrationconfiguration", None)
    team_registration = bool(config and config.team_configuration_id)
    registration_steps = [
        {"label": "Event", "complete": True},
        {"label": "Registration", "current": True},
        {"label": "Confirmation"},
    ]
    team_form = TeamRegistrationForm(request.POST if request.method == "POST" else None) if team_registration else None
    if request.method == "POST":
        if not available:
            return render(request, "participate/registration_start.html", {
                "event": round_obj.track.event, "round": round_obj, "available": False,
                "availability_message": reason, "team_registration": team_registration,
                "team_form": team_form, "registration_steps": registration_steps,
            }, status=409)
        kind = request.POST.get("registration_type")
        if kind == "individual" and not team_registration:
            result = register_individual_service(request.user, round_obj.pk)
            if not result.allowed:
                return render(request, "participate/registration_start.html", {
                    "event": round_obj.track.event, "round": round_obj, "available": False,
                    "availability_message": result.reason, "team_registration": team_registration,
                    "registration_steps": registration_steps,
                }, status=409)
            return render(request, "participate/registration_confirmed.html", {
                "event": round_obj.track.event, "round": round_obj,
            }, status=201)
        if kind == "team" and team_registration and team_form and team_form.is_valid():
            result = create_team_request(
                request.user, round_obj, team_form.cleaned_data["team_name"],
                team_form.cleaned_data["member_emails"],
            )
            if result.allowed:
                invite_links = [(invite.email, invite_token(invite)) for invite in result.request.invites.all()]
                return render(request, "participate/team_request_created.html", {
                    "team_request": result.request, "invite_links": invite_links, "message": result.reason,
                }, status=201)
            team_form.add_error(None, result.reason)
        elif team_form is not None:
            if kind != "team":
                team_form.add_error(None, "Choose team registration to continue.")
        else:
            error_message = "Choose individual registration to continue." if kind != "individual" else ""
            return render(request, "participate/registration_start.html", {
                "event": round_obj.track.event, "round": round_obj, "available": available,
                "availability_message": reason, "team_registration": team_registration,
                "error_message": error_message, "registration_steps": registration_steps,
            }, status=400)
    return render(request, "participate/registration_start.html", {
        "event": round_obj.track.event, "round": round_obj, "available": available,
        "availability_message": reason, "team_registration": team_registration,
        "team_form": team_form, "registration_steps": registration_steps,
    }, status=400 if request.method == "POST" and team_form is not None and team_form.errors else 200)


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


@login_required(login_url="signin")
@require_http_methods(["GET", "POST"])
def create_team_registration_request(request, round_id):
    round_obj = get_object_or_404(
        EventRound.objects.select_related("track__event"),
        pk=round_id, track__event__status="PUBLISHED",
    )
    if request.method == "GET":
        return redirect("registration_start", round_id=round_obj.pk)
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


@login_required(login_url="signin")
def participant_results(request, round_id):
    registrations = list(Registration.objects.filter(
        round_id=round_id,
    ).filter(
        Q(registrar=request.user) | Q(members__user=request.user),
    ).select_related("round__track__event").distinct())
    if not registrations:
        from django.http import Http404
        raise Http404
    states = list(ProgressionState.objects.filter(
        registration__in=registrations, round_id=round_id,
        round__results_published_at__isnull=False,
    ).select_related("registration", "round"))
    if not states:
        from django.http import Http404
        raise Http404
    return render(request, "participate/results.html", {
        "event": registrations[0].round.track.event,
        "round": registrations[0].round,
        "results": states,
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
