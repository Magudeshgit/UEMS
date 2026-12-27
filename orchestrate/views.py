from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_POST
from django.urls import reverse
from provision.models import Event, EventTrack, EventRound, RegistrationConfiguration, TeamConfiguration, RegistrationScopeMap, Cohort, JuryPanelConfiguration, EvaluationTemplate, EvaluationCriteria, FileSubmissionManager, FileSubmissionConfiguration
from orchestrate.services.evaluations import template_has_scores
from orchestrate.services.configuration import delete_configuration
from provision.forms import EventForm, EventRoundForm, EventTrackForm, TeamConfigurationForm, RegistrationConfigurationForm, FileSubmissionConfigurationForm, JuryPanelConfigurationForm
from provision.modules import sidebar_modules, round_modules
from identity.models import Department, YearOfStudy
import json
import math
from provision.fileHelper import create_files
from django.core.signing import Signer
from identity.accesscontrol import isEventCreator
from identity.models import AccessControl, CustomUser, UserInvitation
from identity.policy import can as policy_can
from identity.decorators import *
from django.apps import apps
from django.db.models import Subquery, OuterRef, Q, Count, F, Sum, Exists
from django.db import transaction
from django.contrib import messages
from django.contrib.auth.models import Group
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from django.db.models import ProtectedError

from identity.invitedonboard import send_onboarding_invitations
from .email_helper import send_jury_invitation_email


def _parse_registration_scope_data(post_data, owner):
    cohort_ids = [int(value) for value in post_data.getlist("only_cohort_registration[]")]
    if Cohort.objects.filter(creator=owner, pk__in=cohort_ids).count() != len(set(cohort_ids)):
        raise ValueError("Invalid cohort selection.")
    parsed = {}
    for field in ("scope_student[]", "scope_external[]", "scope_faculty[]"):
        parsed[field] = [json.loads(value) for value in post_data.getlist(field)]
        for entry in parsed[field]:
            if not isinstance(entry, dict):
                raise ValueError("Invalid scope entry.")
            dept_id = int(entry["dept"])
            yos_ids = [int(value) for value in entry.get("yos", [])]
            if not Department.objects.filter(pk=dept_id).exists():
                raise ValueError("Invalid department.")
            if YearOfStudy.objects.filter(pk__in=yos_ids).count() != len(set(yos_ids)):
                raise ValueError("Invalid year of study.")
    return cohort_ids, parsed


def _validated_criteria_data(raw):
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("Criteria must be a list.")
    validated = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("Invalid criterion.")
        title = item.get("title", "").strip()
        raw_max_score = item.get("max_score", 10)
        raw_weightage = item.get("weightage", 1.0)
        if isinstance(raw_max_score, bool) or isinstance(raw_weightage, bool):
            raise ValueError("Invalid criterion values.")
        if isinstance(raw_max_score, float) and not raw_max_score.is_integer():
            raise ValueError("Max score must be an integer.")
        max_score = int(raw_max_score)
        weightage = float(raw_weightage)
        if not title or max_score < 1 or not math.isfinite(weightage) or weightage <= 0:
            raise ValueError("Invalid criterion values.")
        validated.append({"id": item.get("id"), "title": title, "max_score": max_score, "weightage": weightage})
    return validated


def _event_post_data(post_data):
    data = post_data.copy()
    if "macroevent_id" in data and not data.get("macro_event"):
        macro_value = (data.get("macroevent_id") or "").strip()
        data["macro_event"] = "" if macro_value in ("", "0") else macro_value
    return data


def _registration_form_scope_prefill(config):
    scope_key = {
        "MCET Student": "student",
        "External Student": "external",
        "Faculty": "faculty",
    }
    raw_scopes = (
        RegistrationScopeMap.objects
        .filter(registration_config=config)
        .select_related("department", "year_of_study")
    )
    grouped = {}
    for row in raw_scopes:
        cat = scope_key[row.scope_type]
        dept_id = row.department_id
        grouped.setdefault(cat, {})
        if dept_id not in grouped[cat]:
            grouped[cat][dept_id] = {
                "dept": dept_id,
                "dept_label": row.department.name,
                "yos": [],
            }
        if row.year_of_study_id:
            grouped[cat][dept_id]["yos"].append({
                "id": row.year_of_study_id,
                "label": row.year_of_study.name,
            })
    return {cat: list(dept_map.values()) for cat, dept_map in grouped.items()}


def _registration_edit_context(event, config, form=None):
    context = {
        "event": event,
        "config": config,
        "team_configs": TeamConfiguration.objects.filter(event=event),
        "depts": Department.objects.all(),
        "yos": YearOfStudy.objects.all(),
        "scope_prefill": json.dumps(_registration_form_scope_prefill(config)),
        "cohorts": Cohort.objects.filter(creator=event.creator),
        "selected_cohort_ids": list(config.only_cohort_registration.values_list("id", flat=True)),
    }
    if form is not None:
        context["form"] = form
    return context


def _jury_edit_context(event, config, form=None):
    juries_data = [
        {"id": user.id, "name": user.get_full_name() or f"{user.first_name} {user.last_name}".strip(), "email": user.email}
        for user in config.juries.all()
    ]
    invited_qs = UserInvitation.objects.filter(
        context_model=ContentType.objects.get_for_model(JuryPanelConfiguration),
        context_object_id=config.id,
        purpose="Jury Panel Member",
        accepted=False,
    )
    context = {
        "event": event,
        "config": config,
        "templates": EvaluationTemplate.objects.filter(event=event),
        "juries_data_json": juries_data,
        "invited_data_json": [{"email": inv.email} for inv in invited_qs],
    }
    if form is not None:
        context["form"] = form
    return context


@login_required
@is_organizer
def dashboard(request):
    from participate.models import Registration
    readable_event_ids = AccessControl.objects.filter(
        user=request.user,
        content_type__model="event",
        code_name__in=("read_event", "read_event_config"),
        event_id=F("object_id"),
    ).values("event_id")
    events = list(Event.objects.filter(Q(creator=request.user) | Q(pk__in=readable_event_ids)).distinct())
    event_ids = [event.pk for event in events]
    now = timezone.now()
    reg_counts = dict(
        Registration.objects.filter(round__track__event_id__in=event_ids)
        .values("round__track__event_id")
        .annotate(total=Count("id"))
        .values_list("round__track__event_id", "total")
    )
    round_counts = dict(
        EventRound.objects.filter(track__event_id__in=event_ids)
        .values("track__event_id")
        .annotate(total=Count("id"))
        .values_list("track__event_id", "total")
    )
    capacities = dict(
        RegistrationConfiguration.objects.filter(round__track__event_id__in=event_ids)
        .values("round__track__event_id")
        .annotate(total=Sum("max_participants"))
        .values_list("round__track__event_id", "total")
    )
    for event in events:
        event.registration_count = reg_counts.get(event.pk, 0)
        event.registration_capacity = capacities.get(event.pk)
        event.registration_percent = (
            min(100, round(event.registration_count * 100 / event.registration_capacity))
            if event.registration_capacity else 0
        )
        event.rounds_count = round_counts.get(event.pk, 0)
    active_events = sum(1 for event in events if event.active_state() in ("Upcoming", "Ongoing"))
    total_registrations = sum(reg_counts.values())
    live_rounds = EventRound.objects.filter(
        track__event_id__in=event_ids, round_start__lte=now, round_end__gte=now
    ).count()
    return render(request, 'orchestrate/dashboard.html', {
        "my_events": events,
        "total_events": len(events),
        "active_events": active_events,
        "total_registrations": total_registrations,
        "live_rounds": live_rounds,
    })

@login_required
@is_organizer
@can_create_events
def create_event(request):
    created_events = Event.objects.filter(creator = request.user)
    if request.method == 'POST':
        form = EventForm(_event_post_data(request.POST), creator=request.user)
        if not form.is_valid():
            return render(request, 'orchestrate/create_event.html', {"created_events": created_events, "form": form}, status=400)
        try:
            raw_files = (request.POST.get('file_details') or "{}").strip()
            fileUploadedDetails = json.loads(raw_files)
            file_references = create_files(fileUploadedDetails, request.user, public_viewable=True)
        except (json.JSONDecodeError, TypeError, ValueError):
            return HttpResponse("Invalid event file details.", status=400)

        event = form.save(commit=False)
        event.creator = request.user
        event.banner = file_references.get('banner')
        event.poster = file_references.get('poster')
        event.save()
        organizer_group, _ = Group.objects.get_or_create(name="organizer")
        request.user.groups.add(organizer_group)

        messages.success(request, "Event created successfully. Start configuring its modules to get everything set up!")
        return redirect('orchestrate_dashboard')
    
    return render(request, 'orchestrate/create_event.html', {"created_events": created_events})

@login_required
@can_update_event
def edit_event(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    created_events = Event.objects.filter(creator=event.creator).exclude(pk=event.pk)
    
    if request.method == 'POST':
        if event.active_state() == "Completed":
            return HttpResponse("Completed events are read-only.", status=409)
        form = EventForm(_event_post_data(request.POST), instance=event, creator=event.creator)
        if not form.is_valid():
            return render(request, 'orchestrate/edit_event.html', {"event": event, "created_events": created_events, "form": form}, status=400)
        event = form.save(commit=False)
        file_details_str = (request.POST.get('file_details') or "").strip()
        if file_details_str:
            try:
                fileUploadedDetails = json.loads(file_details_str)
                file_references = create_files(fileUploadedDetails, request.user, public_viewable=True)
            except (json.JSONDecodeError, TypeError, ValueError):
                return HttpResponse("Invalid file metadata.", status=400)
        else:
            file_references = {}

        if 'banner' in file_references:
            event.banner = file_references['banner']
        if 'poster' in file_references:
            event.poster = file_references['poster']
            
        event.save()
        messages.success(request, "Event Successfully Updated")
        return redirect('event_dashboard', uuid=event.uuid, event_name=event.event_name)
    
    return render(request, 'orchestrate/edit_event.html', {
        "event": event,
        "created_events": created_events
    })

@login_required
@is_organizer
@has_event_access
@can_create_round
def create_round(request, uuid, track_id):
    event = get_object_or_404(Event, uuid=uuid)
    eligible_track = get_object_or_404(EventTrack, id=track_id, event=event)
    if request.method == "POST":
        form = EventRoundForm(request.POST, event=event, track=eligible_track)
        if not form.is_valid():
            return render(request, 'orchestrate/create_round.html', {'event': event, 'track': eligible_track, 'form': form}, status=400)
        try:
            raw_files = (request.POST.get('file_details') or "{}").strip()
            fileUploadedDetails = json.loads(raw_files)
            file_references = create_files(fileUploadedDetails, request.user, public_viewable=True)
        except (TypeError, ValueError, json.JSONDecodeError):
            return HttpResponse("Invalid round file details.", status=400)

        round_obj = form.save(commit=False)
        round_obj.creator = request.user
        round_obj.track = eligible_track
        round_obj.previous_round = form.cleaned_data.get("previous_round_obj")
        round_obj.poster = file_references.get('round_poster')
        round_obj.save()
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/create_round.html', {'event': event ,'track': eligible_track})

@login_required
@is_organizer
@has_event_access
@can_update_round
def edit_round(request, uuid, round_id):
    event = get_object_or_404(Event, uuid=uuid)
    round = get_object_or_404(EventRound, id=round_id, track__event=event)
    from participate.models import Registration
    if Registration.objects.filter(round=round).exists():
        return HttpResponse("Rounds with participant registrations are read-only.", status=409)
    if request.method == "POST":
        if event.active_state() == "Completed":
            return HttpResponse("Completed events are read-only.", status=409)
        form = EventRoundForm(request.POST, instance=round, event=event, track=round.track)
        if not form.is_valid():
            return render(request, 'orchestrate/edit_round.html', {'event': event, 'round': round, 'form': form}, status=400)
        try:
            raw_files = (request.POST.get('file_details') or "{}").strip()
            fileUploadedDetails = json.loads(raw_files)
            file_references = create_files(fileUploadedDetails, request.user, public_viewable=True)
        except (TypeError, ValueError, json.JSONDecodeError):
            return HttpResponse("Invalid round file details.", status=400)

        round = form.save(commit=False)
        round.previous_round = form.cleaned_data.get("previous_round_obj")
        if file_references.get('round_poster'):
            round.poster = file_references.get('round_poster')

        round.save()
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/edit_round.html', {'event': event, 'round': round})
@login_required
@can_delete_round
@require_POST
def delete_round(request, uuid, round_id):
    event = get_object_or_404(Event, uuid=uuid)
    round = get_object_or_404(EventRound, id=round_id, track__event=event)
    from participate.models import Registration
    if Registration.objects.filter(round=round).exists():
        return HttpResponse("Rounds with participant registrations cannot be deleted.", status=409)
    round.delete()
    return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
@login_required
@can_create_track
def create_track(request, uuid):
    event = get_object_or_404(Event, uuid=uuid)
    if request.method == "POST":
        form = EventTrackForm(request.POST)
        if not form.is_valid():
            return render(request, 'orchestrate/create_track.html', {'event': event, 'form': form}, status=400)
        track = form.save(commit=False)
        track.event = event
        track.creator = request.user
        track.save()
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/create_track.html', {'event': event})

@login_required
@can_update_track
def edit_track(request, uuid, track_id):
    event = get_object_or_404(Event, uuid=uuid)
    track = get_object_or_404(EventTrack, id=track_id, event=event)
    from participate.models import Registration
    if Registration.objects.filter(round__track=track).exists():
        return HttpResponse("Tracks with participant registrations are read-only.", status=409)
    if request.method == "POST":
        form = EventTrackForm(request.POST, instance=track)
        if not form.is_valid():
            return render(request, 'orchestrate/edit_track.html', {'event': event, 'track': track, 'form': form}, status=400)
        form.save()
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/edit_track.html', {'event': event, 'track': track})

@login_required
@can_delete_track
@require_POST
def delete_track(request, uuid, track_id):
    event = get_object_or_404(Event, uuid=uuid)
    track = get_object_or_404(EventTrack, id=track_id, event=event)
    from participate.models import Registration
    if Registration.objects.filter(round__track=track).exists():
        return HttpResponse("Tracks with participant registrations cannot be deleted.", status=409)
    track.delete()
    return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))

@login_required
@is_event_creator
@require_POST
def delete_event(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    if event.active_state() == "Completed":
        return HttpResponse("Completed events are read-only.", status=403)
    from participate.models import Registration
    if Registration.objects.filter(round__track__event=event).exists():
        return HttpResponse("Events with participant registrations cannot be deleted.", status=409)
    event.delete()
    return redirect(reverse("orchestrate_dashboard"))

@login_required
@is_event_creator
@require_POST
def publish_event(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, creator=request.user)
    if event.active_state() == "Completed":
        return HttpResponse("Completed events cannot be published.", status=409)
    event.status = "PUBLISHED"
    event.save(update_fields=["status"])
    return redirect("event_dashboard", uuid=event.uuid, event_name=event.event_name)

@login_required
@has_event_access
def event_dashboard(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    from participate.models import Registration
    registration_count = Registration.objects.filter(round__track__event=event).count()
    capacity_values = RegistrationConfiguration.objects.filter(round__track__event=event).values_list("max_participants", flat=True)
    finite_capacities = [value for value in capacity_values if value is not None]
    registration_capacity = sum(finite_capacities) if finite_capacities else None
    tracks_count = event.tracks.count()
    now = timezone.now()
    current_round = EventRound.objects.filter(
        track__event=event, round_start__lte=now, round_end__gte=now
    ).order_by("round_start").first()
    dashboard_rounds = list(EventRound.objects.filter(track__event=event).select_related("track").annotate(
        has_registrations=Exists(Registration.objects.filter(round_id=OuterRef("pk"))),
    ))
    round_ids = [round_obj.pk for round_obj in dashboard_rounds]
    configured_rounds = {}
    registration_configs = {
        config.round_id: config for config in RegistrationConfiguration.objects.filter(round_id__in=round_ids)
    }
    for module in round_modules():
        model = apps.get_model("provision", module["model"])
        configured_rounds[module["key"]] = set(
            model.objects.filter(round_id__in=round_ids).values_list("round_id", flat=True)
        )
    for round_obj in dashboard_rounds:
        items = []
        for module in round_modules():
            configured = round_obj.pk in configured_rounds[module["key"]]
            if module["key"] == "registration" and configured:
                configured = registration_configs[round_obj.pk].active_state() != "Not set up"
            items.append({**module, "configured": configured})
        round_obj.module_coverage = items
    coverage = {round_obj.pk: round_obj.module_coverage for round_obj in dashboard_rounds}
    dashboard_tracks = list(EventTrack.objects.filter(event=event).prefetch_related("rounds").annotate(
        has_registrations=Exists(Registration.objects.filter(round__track_id=OuterRef("pk"))),
    ))
    event_is_creator = event.creator_id == request.user.pk
    track_ids = [track.pk for track in dashboard_tracks]
    access_grants = set()
    if not event_is_creator:
        scoped_access = AccessControl.objects.filter(
            user=request.user, event=event,
            content_type__model__in=("eventtrack", "eventround"),
            object_id__in=track_ids + round_ids,
            code_name__in=(
                "create_rounds", "update_track_config", "delete_track_config", "update_round_config", "delete_round_config",
                "read_event_report", "read_attendance_report", "read_evaluation_report", "read_file_submission_report",
            ),
        ).values_list("content_type__model", "object_id", "code_name")
        access_grants = set(scoped_access)
    for track in dashboard_tracks:
        track.can_create_round = event_is_creator or ("eventtrack", track.pk, "create_rounds") in access_grants
        track.can_update = event_is_creator or ("eventtrack", track.pk, "update_track_config") in access_grants
        track.can_delete = event_is_creator or ("eventtrack", track.pk, "delete_track_config") in access_grants
    for round_obj in dashboard_rounds:
        round_obj.can_update = event_is_creator or ("eventround", round_obj.pk, "update_round_config") in access_grants
        round_obj.can_delete = event_is_creator or ("eventround", round_obj.pk, "delete_round_config") in access_grants
    report_codes = {
        "registrations": "read_event_report",
        "attendance": "read_attendance_report",
        "evaluations": "read_evaluation_report",
        "submissions": "read_file_submission_report",
    }
    report_access = {
        key: event_is_creator or any(("eventround", round_obj.pk, code) in access_grants for round_obj in dashboard_rounds)
        for key, code in report_codes.items()
    }
    return render(request, 'orchestrate/event_dashboard.html', {
        'event': event, 'registrations_count': registration_count,
        'registration_capacity': registration_capacity,
        'registration_percent': min(100, round(registration_count * 100 / registration_capacity)) if registration_capacity else 0,
        'sidebar_modules': sidebar_modules(), 'round_module_coverage': coverage,
        'dashboard_rounds': dashboard_rounds,
        'dashboard_tracks': dashboard_tracks,
        'event_is_creator': event_is_creator,
        'report_access': report_access,
        'can_create_track': event_is_creator or policy_can(request.user, "create_tracks", event),
        'tracks_count': tracks_count,
        'current_round': current_round.round_name if current_round else None,
        'round_status': "In progress" if current_round else "Not started",
    })

# Modules
@login_required
@is_organizer
@is_event_creator
def manage_access(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid, creator=request.user)
    user_accesses = AccessControl.objects.filter(event=event, event__creator = request.user)
    tpu = user_accesses.values("user__id", "user__first_name", "user__last_name", "user__email").distinct()
    
    round_scoped_models = [
        "eventround", "registrationconfiguration", "jurypanelconfiguration",
        "filesubmissionmanager", "attendanceconfiguration",
        "supportfileeventconfiguration",
    ]
    acts = user_accesses.filter(
        content_type__model__in=round_scoped_models
    ).distinct().values(
        "user__first_name", "user__last_name", "user__id", "object_id"
    ).annotate(
        round_name=Subquery(
            EventRound.objects.filter(
                id=OuterRef("object_id"), track__event=event
            ).values("round_name")),
        track_name=Subquery(
            EventRound.objects.filter(
                id=OuterRef("object_id"), track__event=event
            ).values("track__track_name")))

    delegatory_scopes = user_accesses.values("user__id", "user__first_name", "user__last_name", "user__email").distinct()

    return render(request, 'orchestrate/manage_access.html', {"event": event, "tpu": tpu, "delegatory_scopes": delegatory_scopes, "acts": acts  })

@login_required
@has_event_access
# @can_read_module(module_name="registrationconfiguration")
def registration_configuration(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    eligible_rounds = request.permission_service.eligible_round_per_module(module_name="registrationconfiguration", event_uuid=uuid)
    reg_configs = (
        RegistrationConfiguration.objects
        .filter(round__in=eligible_rounds, round__track__event=event)
        .select_related(
            "round",
            "round__track",
            "team_configuration",
        )
        .prefetch_related(
            "only_cohort_registration",
        )
        .order_by("round__track__track_name", "round__round_name")
    )
    return render(request, 'orchestrate/registration_configuration.html', {
        "event": event,
        "reg_configs": reg_configs,
    })


@login_required
def organizer_registration_list(request, uuid, event_name, round_id):
    event = get_object_or_404(Event, uuid=uuid, event_name=event_name)
    round_obj = get_object_or_404(EventRound.objects.select_related("track__event"),
                                  pk=round_id, track__event=event)
    config = get_object_or_404(RegistrationConfiguration.objects.select_related("round"), round=round_obj)
    if not policy_can(request.user, "read_registration_config", event, config):
        return HttpResponse("You do not have permission to view registrations for this round.", status=403)
    from participate.models import Registration, RegistrationRequest
    registrations = Registration.objects.filter(round=round_obj).select_related(
        "registrar", "team__team_lead",
    ).prefetch_related("members__user").order_by("timestamp")
    pending_requests = RegistrationRequest.objects.filter(
        round=round_obj, status=RegistrationRequest.Status.PENDING,
    ).select_related("leader").prefetch_related("invites").order_by("created_at")
    return render(request, "orchestrate/registration_list.html", {
        "event": event, "round": round_obj, "registrations": registrations,
        "pending_requests": pending_requests, "registration_count": registrations.count(),
    })

@login_required
@has_event_access
@can_update_module(module_name="registrationconfiguration")
def edit_registration_config(request, uuid, event_name, round_id, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    config = get_object_or_404(
        RegistrationConfiguration.objects.select_related("round", "round__track", "team_configuration"),
        id=config_id, round_id=round_id, round__track__event=event,
    )

    from participate.models import Registration
    if Registration.objects.filter(round=config.round).exists():
        return HttpResponse("Registration configuration is read-only after participants register.", status=409)

    # ── POST: wipe-and-replace ─────────────────────────────────────────
    if request.method == "POST":
        fd = request.POST

        form = RegistrationConfigurationForm(fd, instance=config, round=config.round)
        if not form.is_valid():
            return render(request, "orchestrate/edit_registration_config.html", _registration_edit_context(event, config, form=form), status=400)
        try:
            cohort_ids, parsed_scopes = _parse_registration_scope_data(fd, event.creator)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return HttpResponse("Invalid registration scope data.", status=400)
        with transaction.atomic():
            config = form.save(commit=False)
            config.allow_internal_registration = "allow_internal_registration" in fd
            config.allow_external_registration = "allow_external_registration" in fd
            config.allow_faculty_registration = "allow_faculty_registration" in fd
            config.save()
            if cohort_ids:
                config.only_cohort_registration.set(Cohort.objects.filter(creator=event.creator, pk__in=cohort_ids))
            else:
                config.only_cohort_registration.clear()

            RegistrationScopeMap.objects.filter(registration_config=config).delete()
            scope_maps = []
            for field, scope_type in (
                ("scope_student[]", "MCET Student"),
                ("scope_external[]", "External Student"),
            ):
                for entry in parsed_scopes[field]:
                    dept = Department.objects.get(id=entry["dept"])
                    yos = entry.get("yos", [])
                    if yos:
                        for yos_id in yos:
                            scope_maps.append(RegistrationScopeMap(
                                registration_config=config,
                                scope_type=scope_type,
                                department=dept,
                                year_of_study=YearOfStudy.objects.get(id=yos_id),
                            ))
                    else:
                        scope_maps.append(RegistrationScopeMap(
                            registration_config=config,
                            scope_type=scope_type,
                            department=dept,
                            year_of_study=None,
                        ))
            for entry in parsed_scopes["scope_faculty[]"]:
                dept = Department.objects.get(id=entry["dept"])
                scope_maps.append(RegistrationScopeMap(
                    registration_config=config,
                    scope_type="Faculty",
                    department=dept,
                    year_of_study=None,
                ))
            RegistrationScopeMap.objects.bulk_create(scope_maps)
        return redirect(reverse(
            "registration_configuration",
            kwargs={"uuid": event.uuid, "event_name": event.event_name},
        ))

    return render(request, "orchestrate/edit_registration_config.html", _registration_edit_context(event, config))

@login_required
@has_event_access
@can_create_module(module_name="registrationconfiguration")
def create_registration_config(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    existing_rounds = RegistrationConfiguration.objects.filter(round__track__event=event).values("round__id")
    eligible_rounds = EventRound.objects.filter(
        id__in=request.permission_service.create_eligible_rounds_per_module("registrationconfiguration", uuid),
        track__event=event,
    ).exclude(id__in=Subquery(existing_rounds)).select_related("track")

    if request.method == "POST":
        fd = request.POST
        round_obj = get_object_or_404(eligible_rounds, id=fd.get("round_id"))
        form = RegistrationConfigurationForm(fd, round=round_obj)
        if not form.is_valid():
            return render(request, "orchestrate/create_registration_config.html", {
                "event": event,
                "eligible_rounds": eligible_rounds,
                "team_configs": TeamConfiguration.objects.filter(event=event),
                "depts": Department.objects.all(),
                "yos": YearOfStudy.objects.all(),
                "cohorts": Cohort.objects.filter(creator=event.creator),
                "form": form,
            }, status=400)
        try:
            cohort_ids, parsed_scopes = _parse_registration_scope_data(fd, event.creator)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return HttpResponse("Invalid registration scope data.", status=400)

        with transaction.atomic():
            config = form.save(commit=False)
            config.round = round_obj
            config.creator = request.user
            config.save()
            if cohort_ids:
                config.only_cohort_registration.set(Cohort.objects.filter(creator=event.creator, pk__in=cohort_ids))

            scope_maps = []
            for field, scope_type in (
                ("scope_student[]", "MCET Student"),
                ("scope_external[]", "External Student"),
            ):
                for entry in parsed_scopes[field]:
                    dept = Department.objects.get(id=entry["dept"])
                    yos = entry.get("yos", [])
                    if yos:
                        for yos_id in yos:
                            scope_maps.append(RegistrationScopeMap(
                                registration_config=config,
                                scope_type=scope_type,
                                department=dept,
                                year_of_study=YearOfStudy.objects.get(id=yos_id),
                            ))
                    else:
                        scope_maps.append(RegistrationScopeMap(
                            registration_config=config,
                            scope_type=scope_type,
                            department=dept,
                            year_of_study=None,
                        ))
            for entry in parsed_scopes["scope_faculty[]"]:
                dept = Department.objects.get(id=entry["dept"])
                scope_maps.append(RegistrationScopeMap(
                    registration_config=config,
                    scope_type="Faculty",
                    department=dept,
                    year_of_study=None,
                ))
            RegistrationScopeMap.objects.bulk_create(scope_maps)
        return redirect(reverse(
            "registration_configuration",
            kwargs={"uuid": event.uuid, "event_name": event.event_name},
        ))


    context = {
        "event":           event,
        "eligible_rounds": eligible_rounds,
        "team_configs":    TeamConfiguration.objects.filter(event=event),
        "depts":           Department.objects.all(),
        "yos":             YearOfStudy.objects.all(),
        "cohorts":         Cohort.objects.filter(creator=event.creator),
    }
    return render(request, "orchestrate/create_registration_config.html", context)

@login_required
@can_delete_module(module_name="registrationconfiguration")
@require_POST
def delete_registration_config(request, uuid, event_name, round_id, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    config = get_object_or_404(
        RegistrationConfiguration, id=config_id, round_id=round_id,
        round__track__event=event,
    )
    from participate.models import Registration
    if Registration.objects.filter(round=config.round).exists():
        return HttpResponse("Registration configuration cannot be deleted after participants register.", status=409)
    delete_configuration(request.user, config, action="registration_config.delete")

    return redirect(reverse(
        "registration_configuration",
        kwargs={"uuid": event.uuid, "event_name": event.event_name},
    ))

@login_required
@has_event_access
def jury_panel_list(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    eligible_rounds = request.permission_service.eligible_round_per_module(module_name="jurypanelconfiguration", event_uuid=uuid)
    
    panels = JuryPanelConfiguration.objects.filter(
        round__in=eligible_rounds, round__track__event=event
    ).select_related(
        "round", "round__track", "evaluation_template"
    ).prefetch_related(
        "juries"
    ).order_by("round__track__track_name", "round__round_name")
    
    return render(request, 'orchestrate/jury_panel.html', {"event": event, "panels": panels})

@login_required
@has_event_access
@can_create_module(module_name="jurypanelconfiguration")
def create_jury_config(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    eligible_rounds_ids = request.permission_service.create_eligible_rounds_per_module("jurypanelconfiguration", uuid)
    eligible_rounds = EventRound.objects.filter(id__in=eligible_rounds_ids, track__event=event)

    if request.method == "POST":
        fd = request.POST
        round_obj = get_object_or_404(eligible_rounds, id=fd.get("round_id"))
        panel_form = JuryPanelConfigurationForm(fd, round=round_obj)
        if not panel_form.is_valid():
            return render(request, "orchestrate/create_jury_configuration.html", {"event": event, "eligible_rounds": eligible_rounds, "templates": EvaluationTemplate.objects.filter(event=event), "form": panel_form}, status=400)
        try:
            existing_user_ids = [int(u) for u in fd.getlist("existing_users[]")]
        except (ValueError, TypeError):
            return HttpResponse("Invalid jury member selection.", status=400)
        with transaction.atomic():
            panel = panel_form.save(commit=False)
            panel.round = round_obj
            panel.creator = request.user
            panel.save()

            invited_users = fd.getlist("invited_users[]")
            to_user_group = []
            if existing_user_ids:
                users_to_add = CustomUser.objects.filter(id__in=existing_user_ids)
                panel.juries.add(*users_to_add)
                to_user_group = list(users_to_add)

            send_onboarding_invitations(invited_users, event, JuryPanelConfiguration, panel.id, "Jury Panel Member")
            success_msg = "Jury Configuration successfully created."
            if request.POST.get("intimation_email") == "1":
                send_jury_invitation_email(to_user_group, panel)
                success_msg += " Jury Invitation Email has been sent to Jury Members."
        messages.success(request, success_msg)
        return redirect(reverse('jury_panel_list', kwargs={"uuid": event.uuid, "event_name": event.event_name}))

    templates = EvaluationTemplate.objects.filter(event = event)

    context = {
        "event": event,
        "eligible_rounds": eligible_rounds,
        "templates": templates
    }
    return render(request, "orchestrate/create_jury_configuration.html", context)

@login_required
@has_event_access
@can_update_module(module_name="jurypanelconfiguration")
def edit_jury_config(request, uuid, event_name, round_id, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    eligible_rounds_ids = request.permission_service.eligible_round_per_module("jurypanelconfiguration", uuid)
    eligible_rounds = EventRound.objects.filter(id__in=eligible_rounds_ids, track__event=event)

    config = get_object_or_404(
        JuryPanelConfiguration, id=config_id, round_id=round_id,
        round__track__event=event,
    )

    if request.method == "POST":
        fd = request.POST
        if config.evaluations.exists() and str(fd.get("evaluation_template", "")) != str(config.evaluation_template_id or ""):
            return HttpResponse("The panel rubric cannot change after scoring begins.", status=409)
        panel_form = JuryPanelConfigurationForm(fd, instance=config, round=config.round)
        if not panel_form.is_valid():
            return render(request, "orchestrate/edit_jury_configuration.html", _jury_edit_context(event, config, form=panel_form), status=400)
        try:
            existing_user_ids = [int(u) for u in fd.getlist("existing_users[]")]
        except (ValueError, TypeError):
            return HttpResponse("Invalid jury member selection.", status=400)
        with transaction.atomic():
            config = panel_form.save(commit=False)
            config.save()

            config.juries.clear()
            if existing_user_ids:
                users_to_add = CustomUser.objects.filter(id__in=existing_user_ids)
                config.juries.add(*users_to_add)

            submitted_invited_emails = [email.lower() for email in fd.getlist("invited_users[]")]
            existing_invitations = UserInvitation.objects.filter(
                context_model=ContentType.objects.get_for_model(JuryPanelConfiguration),
                context_object_id=config.id,
                purpose="Jury Panel Member",
                accepted=False,
            )
            existing_emails = list(existing_invitations.values_list('email', flat=True))
            existing_invitations.exclude(email__in=submitted_invited_emails).delete()
            new_invites_to_send = [e for e in submitted_invited_emails if e not in existing_emails]
            if new_invites_to_send:
                send_onboarding_invitations(new_invites_to_send, event, JuryPanelConfiguration, config.id, "Jury Panel Member")

        return redirect(reverse('jury_panel_list', kwargs={"uuid": event.uuid, "event_name": event.event_name}))

    return render(request, "orchestrate/edit_jury_configuration.html", _jury_edit_context(event, config))


@login_required
@can_delete_module(module_name="jurypanelconfiguration")
@require_POST
def delete_jury_config(request, uuid, event_name, round_id, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    config = get_object_or_404(
        JuryPanelConfiguration, id=config_id, round_id=round_id,
        round__track__event=event,
    )
    
    if request.method == "POST":
        try:
            delete_configuration(request.user, config, action="jury_panel_config.delete")
            messages.success(request, "Jury panel configuration deleted successfully.")
        except ProtectedError:
            messages.error(request, f"Cannot Delete Jury Configuration {config.jury_panel_name}, as it is actively linked to other configurations.")
            
    return redirect(reverse(
        "jury_panel_list",
        kwargs={"uuid": event.uuid, "event_name": event.event_name},
    ))


@login_required
@has_event_access
def evaluation_template_list(request, uuid, event_name):
    templates = []
    event = get_object_or_404(Event, uuid=uuid)
    if request.permission_service._is_event_creator(event.id) or request.permission_service.can_read_es_module("jurypanelconfiguration", uuid):
        templates = EvaluationTemplate.objects.filter(event=event).annotate(criteria_count=Count('criteria')).order_by('-created_at')
    
    context = {
        "event": event,
        "templates": templates
    }
    return render(request, "orchestrate/evaluation_template.html", context)

@login_required
@has_event_access
@can_create_es_module(module_name="jurypanelconfiguration")
def create_evaluation_template(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)

    if request.method == "POST":
        template_name = (request.POST.get("template_name") or "").strip()
        try:
            criteria_data = _validated_criteria_data(request.POST.get("criteria_data", "[]"))
        except (json.JSONDecodeError, ValueError, TypeError, AttributeError):
            return HttpResponse("Invalid evaluation criteria.", status=400)
        if not template_name:
            return HttpResponse("Template name is required.", status=400)

        with transaction.atomic():
            template = EvaluationTemplate.objects.create(
                event=event,
                template_name=template_name,
                creator=request.user
            )
            if criteria_data:
                new_criteria = [
                    EvaluationCriteria(
                        criteria_title=c["title"],
                        max_score=c["max_score"],
                        weightage=c["weightage"],
                        creator=request.user
                    )
                    for c in criteria_data
                ]
                created_criteria = EvaluationCriteria.objects.bulk_create(new_criteria)
                template.criteria.set(created_criteria)

        messages.success(request, "Evaluation template created successfully.")
        return redirect(reverse("evaluation_template_list", kwargs={"uuid": event.uuid, "event_name": event.event_name}))

    return render(request, "orchestrate/create_evaluation_template.html", {
        "event": event,
    })

@login_required
@has_event_access
@can_update_es_module(module_name="jurypanelconfiguration")
def edit_evaluation_template(request, uuid, event_name, template_id):
    event = get_object_or_404(Event, uuid=uuid)
    template = get_object_or_404(
        EvaluationTemplate.objects.prefetch_related('criteria'),
        id=template_id, event=event,
    )
    criteria_locked = template_has_scores(template)
    if request.method == "POST" and criteria_locked:
        return HttpResponse("Evaluation criteria cannot change after scoring begins.", status=409)

    if request.method == "POST":
        try:
            criteria_data = _validated_criteria_data(request.POST.get("criteria_data", "[]"))
        except (json.JSONDecodeError, ValueError, TypeError, AttributeError):
            return HttpResponse("Invalid evaluation criteria.", status=400)
        template_name = request.POST.get("template_name", "").strip()
        if not template_name:
            return HttpResponse("Template name is required.", status=400)
        resolved_criteria = []
        seen_ids = set()
        for row in criteria_data:
            criteria_id = row.get("id")
            values = {
                "criteria_title": row["title"],
                "max_score": row["max_score"],
                "weightage": row["weightage"],
            }
            if criteria_id:
                if not isinstance(criteria_id, int) or isinstance(criteria_id, bool) or criteria_id <= 0 or criteria_id in seen_ids:
                    return HttpResponse("Invalid evaluation criteria.", status=400)
                criterion = template.criteria.filter(pk=criteria_id).first()
                if criterion is None:
                    return HttpResponse("Invalid evaluation criteria.", status=400)
                seen_ids.add(criteria_id)
                resolved_criteria.append((criterion, values))
            else:
                resolved_criteria.append((None, values))

        with transaction.atomic():
            template.template_name = template_name
            template.save()
            retained_ids = []
            for criterion, values in resolved_criteria:
                if criterion is None:
                    criterion = EvaluationCriteria.objects.create(**values, creator=request.user)
                    template.criteria.add(criterion)
                else:
                    for field, value in values.items():
                        setattr(criterion, field, value)
                    criterion.save()
                retained_ids.append(criterion.pk)
            template.criteria.remove(*template.criteria.exclude(pk__in=retained_ids))

        messages.success(request, "Evaluation template updated successfully.")
        return redirect(reverse("evaluation_template_list", kwargs={"uuid": event.uuid, "event_name": event.event_name}))

    # Prepare existing criteria formatted as JSON for the frontend
    existing_criteria = [
        {
            "id": c.pk,
            "title": c.criteria_title,
            "max_score": c.max_score,
            "weightage": c.weightage
        }
        for c in template.criteria.all()
    ]

    return render(request, "orchestrate/edit_evaluation_template.html", {
        "event": event,
        "template": template,
        "existing_criteria": existing_criteria,
        "criteria_locked": criteria_locked,
    })

@login_required
@has_event_access
@can_delete_es_module(module_name="jurypanelconfiguration")
@require_POST
def delete_evaluation_template(request, uuid, event_name, template_id):
    event = get_object_or_404(Event, uuid=uuid)
    template = get_object_or_404(EvaluationTemplate, id=template_id, event=event)
    
    if request.method == "POST":
        criteria = list(template.criteria.all())
        try:
            with transaction.atomic():
                delete_configuration(request.user, template, action="evaluation_template.delete")
                for criterion in criteria:
                    if not criterion.evaluationtemplate_set.exists():
                        criterion.delete()
            messages.success(request, "Evaluation template deleted successfully.")

        except ProtectedError:
            regconfigs = ",".join(list(template.evaluation_template.all().values_list("round__round_name" ,flat=True)))
            messages.error(request, f"Cannot Delete Evaluation Template {template.template_name}, as it is actively linked to jury configuration of round(s) {regconfigs} ")

    
    return redirect(reverse("evaluation_template_list", kwargs={"uuid": event.uuid, "event_name": event.event_name}))


# ─────────────────────────────────────────────────────────────────────────────
# Team Configuration Module
# ─────────────────────────────────────────────────────────────────────────────

@login_required
@has_event_access
def team_configuration_list(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    configs = ()
    if request.permission_service._is_event_creator(event.id) or request.permission_service.can_read_es_module("teamconfiguration", uuid):
        configs = (		
			TeamConfiguration.objects
			.filter(event=event)
			.select_related("event")
		)
        
    return render(request, "orchestrate/team_configuration.html", {
        "event": event,
        "configs": configs,
    })


@login_required
@has_event_access
@can_create_es_module(module_name="teamconfiguration")
def create_team_config(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)

    if request.method == "POST":
        form = TeamConfigurationForm(request.POST)
        if not form.is_valid():
            return render(request, "orchestrate/create_team_config.html", {"event": event, "form": form}, status=400)
        config = form.save(commit=False)
        config.event = event
        config.creator = request.user
        config.save()
        messages.success(request, "Team configuration created successfully.")
        return redirect(reverse(
            "team_configuration_list",
            kwargs={"uuid": event.uuid, "event_name": event.event_name},
        ))

    return render(request, "orchestrate/create_team_config.html", {
        "event": event,
    })


@login_required
@has_event_access
@can_update_es_module(module_name="teamconfiguration")
def edit_team_config(request, uuid, event_name, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    config = get_object_or_404(TeamConfiguration, id=config_id, event=event)

    if request.method == "POST":
        if RegistrationConfiguration.objects.filter(
            team_configuration=config, round__registrations__isnull=False,
        ).exists():
            return HttpResponse("Team configurations with participant registrations cannot be edited.", status=409)
        form = TeamConfigurationForm(request.POST, instance=config)
        if not form.is_valid():
            return render(request, "orchestrate/edit_team_config.html", {"event": event, "config": config, "form": form}, status=400)
        form.save()
        messages.success(request, "Team configuration updated successfully.")
        return redirect(reverse(
            "team_configuration_list",
            kwargs={"uuid": event.uuid, "event_name": event.event_name},
        ))

    return render(request, "orchestrate/edit_team_config.html", {
        "event": event,
        "config": config,
    })


@login_required
@can_delete_es_module(module_name="teamconfiguration")
@require_POST
def delete_team_config(request, uuid, event_name, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    config = get_object_or_404(TeamConfiguration, id=config_id, event=event)

    if request.method == "POST":
        try:
            delete_configuration(request.user, config, action="team_config.delete")
            messages.success(request, "Team configuration deleted successfully.")
        except ProtectedError:
            regconfigs = ",".join(list(config.registrationconfiguration_set.all().values_list("round__round_name" ,flat=True)))
            messages.error(request, f"Cannot Delete Team Configuration {config.team_configuration_name}, as it is actively linked to registration configuration of round(s) {regconfigs} ")

    return redirect(reverse(
        "team_configuration_list",
        kwargs={"uuid": event.uuid, "event_name": event.event_name},
    ))


@login_required
@is_organizer
def testemail(request):
    return render(request, 'orchestrate/test-email.html')


# ─────────────────────────────────────────────────────────────────────────────
# File Submission Configuration Module
# ─────────────────────────────────────────────────────────────────────────────

@login_required
@has_event_access
def file_submission_list(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    eligible_rounds = request.permission_service.eligible_round_per_module(module_name="filesubmissionmanager", event_uuid=uuid)

    managers = (
        FileSubmissionManager.objects
        .filter(round__in=eligible_rounds, round__track__event=event)
        .select_related("round", "round__track", "creator")
        .prefetch_related("file_requirements")
        .order_by("round__track__track_name", "round__round_name")
    )

    return render(request, 'orchestrate/file_submission_list.html', {
        "event": event,
        "managers": managers,
    })


@login_required
@has_event_access
@can_create_module(module_name="filesubmissionmanager")
def create_file_submission(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    eligible_rounds_ids = request.permission_service.create_eligible_rounds_per_module("filesubmissionmanager", uuid)
    eligible_rounds = EventRound.objects.filter(
        id__in=eligible_rounds_ids, track__event=event
    ).select_related("track")

    if request.method == "POST":
        fd = request.POST
        round_obj = get_object_or_404(eligible_rounds, id=fd.get("round_id"))
        try:
            file_configs = json.loads(fd.get("file_configs_data", "[]"))
            if not isinstance(file_configs, list):
                raise ValueError
        except (json.JSONDecodeError, ValueError):
            return HttpResponse("Invalid file configuration data.", status=400)

        validated_configs = []
        for item in file_configs:
            if not isinstance(item, dict):
                return HttpResponse("Invalid file configuration data.", status=400)
            mime_value = item.get("file_mime", [])
            form = FileSubmissionConfigurationForm({
                "file_name": item.get("file_name", ""),
                "file_description": item.get("file_description", ""),
                "file_mime": mime_value if isinstance(mime_value, str) else json.dumps(mime_value),
                "max_file_size": item.get("max_file_size", 0),
                "upload_window_start": item.get("upload_window_start"),
                "upload_window_end": item.get("upload_window_end"),
            }, round=round_obj)
            if not form.is_valid():
                return HttpResponse("Invalid file configuration values.", status=400)
            validated_configs.append(form.cleaned_data)

        with transaction.atomic():
            manager = FileSubmissionManager.objects.create(
                round=round_obj, context=fd.get("context", ""), description="", creator=request.user,
            )
            FileSubmissionConfiguration.objects.bulk_create([
                FileSubmissionConfiguration(
                    file_submission_manager=manager,
                    file_name=values["file_name"],
                    file_description=values["file_description"],
                    file_mime=values["file_mime"],
                    max_file_size=values["max_file_size"],
                    upload_window_start=values["upload_window_start"],
                    upload_window_end=values["upload_window_end"],
                    file_template=values.get("file_template"),
                    creator=request.user,
                ) for values in validated_configs
            ])
        messages.success(request, "File Submission Configuration created successfully.")
        return redirect(reverse(
            "file_submission_list",
            kwargs={"uuid": event.uuid, "event_name": event.event_name},
        ))

    context = {
        "event": event,
        "eligible_rounds": eligible_rounds,
    }
    return render(request, "orchestrate/create_file_submission.html", context)


@login_required
@has_event_access
@can_update_module(module_name="filesubmissionmanager")
def edit_file_submission(request, uuid, event_name, round_id, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    manager = get_object_or_404(
        FileSubmissionManager.objects.select_related("round", "round__track"),
        id=config_id, round_id=round_id, round__track__event=event,
    )

    from participate.models import Registration, RoundFileSubmission
    if Registration.objects.filter(round=manager.round).exists() or RoundFileSubmission.objects.filter(file_submission_requirement__file_submission_manager=manager).exists():
        return HttpResponse("File submission settings are read-only after participants register.", status=409)

    if request.method == "POST":
        fd = request.POST
        try:
            file_configs = json.loads(fd.get("file_configs_data", "[]"))
            if not isinstance(file_configs, list) or not all(isinstance(item, dict) for item in file_configs):
                raise ValueError
        except (json.JSONDecodeError, ValueError):
            return HttpResponse("Invalid file configuration data.", status=400)

        validated_configs = []
        seen_row_ids = set()
        for item in file_configs:
            mime_value = item.get("file_mime", [])
            form_data = {
                "file_name": item.get("file_name", ""),
                "file_description": item.get("file_description", ""),
                "file_mime": mime_value if isinstance(mime_value, str) else json.dumps(mime_value),
                "max_file_size": item.get("max_file_size", 0),
                "upload_window_start": item.get("upload_window_start"),
                "upload_window_end": item.get("upload_window_end"),
            }
            row_id = item.get("id")
            row = None
            if row_id is not None and row_id != "":
                if isinstance(row_id, bool) or not isinstance(row_id, int) or row_id <= 0 or row_id in seen_row_ids:
                    return HttpResponse("Invalid file configuration row ID.", status=400)
                row = manager.file_requirements.filter(pk=row_id).first()
                if row is None:
                    return HttpResponse("Invalid file configuration row ID.", status=400)
                seen_row_ids.add(row_id)
            form = FileSubmissionConfigurationForm(form_data, instance=row, round=manager.round)
            if not form.is_valid():
                return HttpResponse("Invalid file configuration values.", status=400)
            validated_configs.append((row, form.cleaned_data))

        with transaction.atomic():
            manager.context = fd.get("context", "")
            manager.description = fd.get("description", "")
            manager.save()
            retained_ids = []
            for row, values in validated_configs:
                row = row or FileSubmissionConfiguration()
                for field in ("file_name", "file_description", "file_mime", "max_file_size", "upload_window_start", "upload_window_end", "file_template"):
                    setattr(row, field, values.get(field))
                row.file_submission_manager = manager
                row.creator = row.creator or request.user
                row.save()
                retained_ids.append(row.pk)
            manager.file_requirements.exclude(pk__in=retained_ids).delete()

        messages.success(request, "File Submission Configuration updated successfully.")
        return redirect(reverse(
            "file_submission_list",
            kwargs={"uuid": event.uuid, "event_name": event.event_name},
        ))

    # Prepare existing file configs for frontend pre-population
    existing_configs = [
        {
            "id": fc.pk,
            "file_name": fc.file_name,
            "file_description": fc.file_description or "",
            "file_mime": json.loads(fc.file_mime) if fc.file_mime else [],
            "max_file_size": str(fc.max_file_size),
            "upload_window_start": fc.upload_window_start.strftime("%Y-%m-%dT%H:%M") if fc.upload_window_start else "",
            "upload_window_end": fc.upload_window_end.strftime("%Y-%m-%dT%H:%M") if fc.upload_window_end else "",
        }
        for fc in manager.file_requirements.all()
    ]

    context = {
        "event": event,
        "manager": manager,
        "existing_configs_json": json.dumps(existing_configs),
    }
    return render(request, "orchestrate/edit_file_submission.html", context)


@login_required
@can_delete_module(module_name="filesubmissionmanager")
@require_POST
def delete_file_submission(request, uuid, event_name, round_id, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    manager = get_object_or_404(
        FileSubmissionManager, id=config_id, round_id=round_id,
        round__track__event=event,
    )

    from participate.models import Registration, RoundFileSubmission
    if Registration.objects.filter(round=manager.round).exists() or RoundFileSubmission.objects.filter(file_submission_requirement__file_submission_manager=manager).exists():
        return HttpResponse("File submission settings cannot be deleted after participants register.", status=409)

    if request.method == "POST":
        try:
            delete_configuration(request.user, manager, action="file_submission_config.delete")
            messages.success(request, "File Submission Configuration deleted successfully.")
        except ProtectedError:
            messages.error(request, f"Cannot delete this File Submission Configuration as it is linked to other records.")

    return redirect(reverse(
        "file_submission_list",
        kwargs={"uuid": event.uuid, "event_name": event.event_name},
    ))
