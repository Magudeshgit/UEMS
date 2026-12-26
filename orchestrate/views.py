from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_POST
from django.urls import reverse
from provision.models import Event, EventTrack, EventRound, RegistrationConfiguration, TeamConfiguration, RegistrationScopeMap, Cohort, JuryPanelConfiguration, EvaluationTemplate, EvaluationCriteria, FileSubmissionManager, FileSubmissionConfiguration
from provision.forms import EventForm, EventRoundForm, TeamConfigurationForm, RegistrationConfigurationForm, FileSubmissionConfigurationForm, JuryPanelConfigurationForm
from provision.modules import sidebar_modules, round_modules
from identity.models import Department, YearOfStudy
import json
from provision.fileHelper import create_files
from django.core.signing import Signer
from identity.accesscontrol import isEventCreator
from identity.models import AccessControl, CustomUser, UserInvitation
from identity.decorators import *
from django.db.models import Subquery, OuterRef, Q, Count
from django.contrib import messages
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.db.models import ProtectedError

from identity.invitedonboard import send_onboarding_invitations
from .email_helper import send_jury_invitation_email

@login_required
@is_organizer
def dashboard(request):
    events = Event.objects.filter(
            Q(creator=request.user) |
            Q(accesscontrol__user=request.user)).distinct()
    return render(request, 'orchestrate/dashboard.html', {"my_events": events})

@login_required
@is_organizer
@can_create_events
def create_event(request):
    created_events = Event.objects.filter(creator = request.user)
    if request.method == 'POST':
        # Data pre-processing
        fileUploadedDetails = json.loads(request.POST.get('file_details'))
        file_references = create_files(fileUploadedDetails, request.user)

        Event.objects.create(
            event_name = request.POST.get('event_name'),
            event_short_description = request.POST.get('event_short_description'),
            event_long_description = request.POST.get('event_long_description'),
            event_tags = request.POST.get('event_tags'),
            
            event_start = request.POST.get('event_start'),
            event_end = request.POST.get('event_end'),
            event_venue = request.POST.get('event_venue'),
            event_generic = request.POST.get('event_generic'),

            organizer_name = request.POST.get('organizer_name'),
            creator = request.user,
            macro_event = None if request.POST.get("macroevent_id") == None else created_events.get(id = int(request.POST.get("macroevent_id"))),
            banner = file_references['banner'],
            poster = file_references['poster'],
            
        )
        request.user.groups.add(Group.objects.get(name="organizer"))

        messages.success(request, "Event created successfully. Start configuring its modules to get everything set up!")
        return redirect('orchestrate_dashboard')
    
    return render(request, 'orchestrate/create_event.html', {"created_events": created_events})

@login_required
@can_update_event
def edit_event(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    created_events = Event.objects.filter(creator=request.user)
    
    if request.method == 'POST':
        if event.active_state() == "Completed":
            return HttpResponse("Completed events are read-only.", status=409)
        form = EventForm(request.POST, instance=event)
        if not form.is_valid():
            return render(request, 'orchestrate/edit_event.html', {"event": event, "created_events": created_events, "form": form}, status=400)
        event = form.save(commit=False)
        # Data pre-processing for files
        file_details_str = request.POST.get('file_details')
        if file_details_str:
            fileUploadedDetails = json.loads(file_details_str)
            file_references = create_files(fileUploadedDetails, request.user)
        else:
            file_references = {}

        event.event_name = request.POST.get('event_name')
        event.event_short_description = request.POST.get('event_short_description')
        event.event_long_description = request.POST.get('event_long_description')
        event.event_tags = request.POST.get('event_tags')
        
        event.event_start = request.POST.get('event_start')
        event.event_end = request.POST.get('event_end')
        event.event_venue = request.POST.get('event_venue')
        event.event_generic = request.POST.get('event_generic')
        event.organizer_name = request.POST.get('organizer_name')
        
        macro_event_id = request.POST.get("macroevent_id")
        event.macro_event = None if not macro_event_id else created_events.filter(id=int(macro_event_id)).first()
        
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
        form = EventRoundForm(request.POST, event=event)
        if not form.is_valid():
            return render(request, 'orchestrate/create_round.html', {'event': event, 'track': eligible_track, 'form': form}, status=400)
        formData = request.POST
        fileUploadedDetails = json.loads(request.POST.get('file_details'))
        file_references = create_files(fileUploadedDetails, request.user)

        EventRound.objects.create(
            round_name = formData.get('round_name'),
            round_description = formData.get('round_description'),
            round_generic = formData.get('round_generic'),
            round_mode = formData.get('round_mode'),
            round_start = formData.get('round_start'),
            round_end = formData.get('round_end'),
            round_venue = formData.get('round_venue'),
            compulsory_participation = True if formData.get('compulsory_participation') == 'on' else False,
            creator = request.user,

            track = eligible_track,
            previous_round = EventRound.objects.filter(
                id=formData.get('previous_round_id'), track__event=event
            ).first(),
            poster = file_references.get('round_poster') 
        )
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/create_round.html', {'event': event ,'track': eligible_track})

@login_required
@is_organizer
@has_event_access
@can_update_round
def edit_round(request, uuid, round_id):
    event = get_object_or_404(Event, uuid=uuid)
    round = get_object_or_404(EventRound, id=round_id, track__event=event)
    if request.method == "POST":
        if event.active_state() == "Completed":
            return HttpResponse("Completed events are read-only.", status=409)
        form = EventRoundForm(request.POST, instance=round, event=event)
        if not form.is_valid():
            return render(request, 'orchestrate/edit_round.html', {'event': event, 'round': round, 'form': form}, status=400)
        formData = request.POST

        fileUploadedDetails = json.loads(request.POST.get('file_details'))
        file_references = create_files(fileUploadedDetails, request.user)

        round.round_name = formData.get('round_name')
        round.round_description = formData.get('round_description')
        round.round_generic = formData.get('round_generic')
        round.round_mode = formData.get('round_mode')
        round.round_start = formData.get('round_start')
        round.round_end = formData.get('round_end')
        round.round_venue = formData.get('round_venue')
        round.compulsory_participation = True if formData.get('compulsory_participation') == 'on' else False

        round.previous_round = EventRound.objects.filter(
            id=formData.get('previous_round_id'), track__event=event
        ).first()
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
        EventTrack.objects.create(
            event = event,
            track_name = request.POST.get('track_name'),
            track_description = request.POST.get('track_description'),
            creator = request.user
        )
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/create_track.html', {'event': event})

@login_required
@can_update_track
def edit_track(request, uuid, track_id):
    event = get_object_or_404(Event, uuid=uuid)
    track = get_object_or_404(EventTrack, id=track_id, event=event)
    if request.method == "POST":
        track.track_name = request.POST.get('track_name')
        track.track_description = request.POST.get('track_description')
        track.save()
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/edit_track.html', {'event': event, 'track': track})

@login_required
@can_delete_track
@require_POST
def delete_track(request, uuid, track_id):
    event = get_object_or_404(Event, uuid=uuid)
    track = get_object_or_404(EventTrack, id=track_id, event=event)
    track.delete()
    return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))

@login_required
@is_event_creator
@require_POST
def delete_event(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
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
    coverage = {}
    for round_obj in EventRound.objects.filter(track__event=event):
        items = []
        for module in round_modules():
            model = globals()[module["model"]]
            configured = model.objects.filter(round=round_obj).exists()
            if module["key"] == "registration" and configured:
                configured = model.objects.get(round=round_obj).active_state() != "Not set up"
            items.append({**module, "configured": configured})
        round_obj.module_coverage = items
        coverage[round_obj.pk] = items
    return render(request, 'orchestrate/event_dashboard.html', {
        'event': event, 'registrations_count': registration_count,
        'registration_capacity': registration_capacity,
        'registration_percent': min(100, round(registration_count * 100 / registration_capacity)) if registration_capacity else 0,
        'sidebar_modules': sidebar_modules(), 'round_module_coverage': coverage,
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
@has_event_access
@can_update_module(module_name="registrationconfiguration")
def edit_registration_config(request, uuid, event_name, round_id, config_id):
    event = get_object_or_404(Event, uuid=uuid)
    config = get_object_or_404(
        RegistrationConfiguration.objects.select_related("round", "round__track", "team_configuration"),
        id=config_id, round_id=round_id, round__track__event=event,
    )

    # ── POST: wipe-and-replace ─────────────────────────────────────────
    if request.method == "POST":
        fd = request.POST

        form = RegistrationConfigurationForm(fd, instance=config, round=config.round)
        if not form.is_valid():
            return render(request, "orchestrate/edit_registration_config.html", {"event": event, "config": config, "form": form}, status=400)
        config = form.save(commit=False)
        # Checkboxes are only present in POST when checked
        config.allow_internal_registration = "allow_internal_registration" in fd
        config.allow_external_registration = "allow_external_registration" in fd
        config.allow_faculty_registration  = "allow_faculty_registration"  in fd
        # Cohort-only override
        cohort_ids = fd.getlist("only_cohort_registration[]")
        config.save()
        if cohort_ids:
            config.only_cohort_registration.set(Cohort.objects.filter(id__in=[int(i) for i in cohort_ids]))
        else:
            config.only_cohort_registration.clear()

        # Wipe all existing scope maps, then rebuild from submitted data
        RegistrationScopeMap.objects.filter(registration_config=config).delete()

        scope_maps = []

        # MCET Students — payload per card: {"dept": id, "yos": [id, ...]}
        for entry_json in fd.getlist("scope_student[]"):
            entry = json.loads(entry_json)
            dept  = Department.objects.get(id=entry["dept"])
            yos   = entry.get("yos", [])
            if yos:
                for yos_id in yos:
                    scope_maps.append(RegistrationScopeMap(
                        registration_config=config,
                        scope_type="MCET Student",
                        department=dept,
                        year_of_study=YearOfStudy.objects.get(id=yos_id),
                    ))
            else:
                scope_maps.append(RegistrationScopeMap(
                    registration_config=config,
                    scope_type="MCET Student",
                    department=dept,
                    year_of_study=None,
                ))

        # External Students — same payload structure
        for entry_json in fd.getlist("scope_external[]"):
            entry = json.loads(entry_json)
            dept  = Department.objects.get(id=entry["dept"])
            yos   = entry.get("yos", [])
            if yos:
                for yos_id in yos:
                    scope_maps.append(RegistrationScopeMap(
                        registration_config=config,
                        scope_type="External Student",
                        department=dept,
                        year_of_study=YearOfStudy.objects.get(id=yos_id),
                    ))
            else:
                scope_maps.append(RegistrationScopeMap(
                    registration_config=config,
                    scope_type="External Student",
                    department=dept,
                    year_of_study=None,
                ))

        # Faculty — payload: {"dept": id, "yos": []} (no yos by design)
        for entry_json in fd.getlist("scope_faculty[]"):
            entry = json.loads(entry_json)
            dept  = Department.objects.get(id=entry["dept"])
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


    SCOPE_KEY = {
        "MCET Student":     "student",
        "External Student": "external",
        "Faculty":          "faculty",
    }

    raw_scopes = (
        RegistrationScopeMap.objects
        .filter(registration_config=config)
        .select_related("department", "year_of_study")
    )

    # Group: category → dept_id → card dict
    grouped = {}
    for row in raw_scopes:
        cat     = SCOPE_KEY[row.scope_type]
        dept_id = row.department_id
        grouped.setdefault(cat, {})
        if dept_id not in grouped[cat]:
            grouped[cat][dept_id] = {
                "dept":       dept_id,
                "dept_label": row.department.name,
                "yos":        [],
            }
        if row.year_of_study_id:
            grouped[cat][dept_id]["yos"].append({
                "id":    row.year_of_study_id,
                "label": row.year_of_study.name,
            })

    scope_prefill = {
        cat: list(dept_map.values())
        for cat, dept_map in grouped.items()
    }

    selected_cohort_ids = list(config.only_cohort_registration.values_list("id", flat=True))

    context = {
        "event":               event,
        "config":              config,
        "team_configs":        TeamConfiguration.objects.filter(event=event),
        "depts":               Department.objects.all(),
        "yos":                 YearOfStudy.objects.all(),
        "scope_prefill":       json.dumps(scope_prefill),
        "cohorts":             Cohort.objects.all(),
        "selected_cohort_ids": selected_cohort_ids,
    }
    return render(request, "orchestrate/edit_registration_config.html", context)

@login_required
@has_event_access
@can_create_module(module_name="registrationconfiguration")
def create_registration_config(request, uuid, event_name):
    event = get_object_or_404(Event, uuid=uuid)
    existing_rounds = RegistrationConfiguration.objects.filter(round__track__event=event).values("round__id")
    AccessControl.objects.filter(event=event, content_type__model="registrationconfiguration", code_name__icontains="create").values("object_id")
    eligible_rounds = EventRound.objects.filter(
        id__in=request.permission_service.eligible_round_per_module("registrationconfiguration", uuid),
        track__event=event,
    ).exclude(id__in=Subquery(existing_rounds)).select_related("track")

    if request.method == "POST":
        fd = request.POST        
        config = RegistrationConfiguration.objects.create(
            round=eligible_rounds.get(id=fd.get("round_id")),
            registration_start=fd.get("registration_start"),
            registration_end=fd.get("registration_end"),
            max_participants=fd.get("max_participants") or None,
            team_configuration=TeamConfiguration.objects.filter(
                id=fd.get("team_configuration"), event=event
            ).first() if fd.get("team_configuration") else None,
            allow_internal_registration = "allow_internal_registration" in fd,
            allow_external_registration = "allow_external_registration" in fd,
            allow_faculty_registration  = "allow_faculty_registration"  in fd,
        )
        cohort_ids = fd.getlist("only_cohort_registration[]")
        if cohort_ids:
            config.only_cohort_registration.set(Cohort.objects.filter(id__in=[int(i) for i in cohort_ids]))
        
        scope_maps = []
        for entry_json in fd.getlist("scope_student[]"):
            entry = json.loads(entry_json)
            dept  = Department.objects.get(id=entry["dept"])
            yos   = entry.get("yos", [])
            if yos:
                for yos_id in yos:
                    scope_maps.append(RegistrationScopeMap(
                        registration_config=config,
                        scope_type="MCET Student",
                        department=dept,
                        year_of_study=YearOfStudy.objects.get(id=yos_id),
                    ))
            else:
                scope_maps.append(RegistrationScopeMap(
                    registration_config=config,
                    scope_type="MCET Student",
                    department=dept,
                    year_of_study=None,
                ))

        # External Students — same payload structure
        for entry_json in fd.getlist("scope_external[]"):
            entry = json.loads(entry_json)
            dept  = Department.objects.get(id=entry["dept"])
            yos   = entry.get("yos", [])
            if yos:
                for yos_id in yos:
                    scope_maps.append(RegistrationScopeMap(
                        registration_config=config,
                        scope_type="External Student",
                        department=dept,
                        year_of_study=YearOfStudy.objects.get(id=yos_id),
                    ))
            else:
                scope_maps.append(RegistrationScopeMap(
                    registration_config=config,
                    scope_type="External Student",
                    department=dept,
                    year_of_study=None,
                ))

        # Faculty — payload: {"dept": id, "yos": []} (no yos by design)
        for entry_json in fd.getlist("scope_faculty[]"):
            entry = json.loads(entry_json)
            dept  = Department.objects.get(id=entry["dept"])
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
        "cohorts":         Cohort.objects.all(),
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
    config.delete()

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
    existing_rounds = JuryPanelConfiguration.objects.filter(round__track__event=event).values("round__id")
    eligible_rounds_ids = request.permission_service.create_eligible_rounds_per_module("jurypanelconfiguration", uuid)
    eligible_rounds = EventRound.objects.filter(id__in=eligible_rounds_ids, track__event=event)

    if request.method == "POST":
        fd = request.POST
        round_obj = get_object_or_404(eligible_rounds, id=fd.get("round_id"))
        panel_form = JuryPanelConfigurationForm(fd)
        if not panel_form.is_valid():
            return render(request, "orchestrate/create_jury_configuration.html", {"event": event, "eligible_rounds": eligible_rounds, "templates": EvaluationTemplate.objects.filter(event=event), "form": panel_form}, status=400)
    
        template_id = fd.get("evaluation_template")
        template = EvaluationTemplate.objects.filter(id=template_id, event=event).first() if template_id else None
        panel = panel_form.save(commit=False)
        panel.round = round_obj
        panel.evaluation_template = template
        panel.creator = request.user
        panel.save()

        existing_users = fd.getlist("existing_users[]")
        invited_users = fd.getlist("invited_users[]")
        to_user_group = []
        if existing_users:
            users_to_add = CustomUser.objects.filter(id__in=[int(u) for u in existing_users])
            panel.juries.add(*users_to_add)
            to_user_group = users_to_add

        # Send Email for New Users
        send_onboarding_invitations(invited_users, event, JuryPanelConfiguration, panel.id, "Jury Panel Member")
        
        # Send Invitation Email for Existing Users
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
    existing_rounds = JuryPanelConfiguration.objects.filter(round__track__event=event).values("round__id")
    eligible_rounds_ids = request.permission_service.eligible_round_per_module("jurypanelconfiguration", uuid)
    eligible_rounds = EventRound.objects.filter(id__in=eligible_rounds_ids, track__event=event)

    config = get_object_or_404(
        JuryPanelConfiguration, id=config_id, round_id=round_id,
        round__track__event=event,
    )

    if request.method == "POST":
        fd = request.POST
        panel_form = JuryPanelConfigurationForm(fd, instance=config)
        if not panel_form.is_valid():
            return render(request, "orchestrate/edit_jury_configuration.html", {"event": event, "config": config, "templates": EvaluationTemplate.objects.filter(event=event), "form": panel_form}, status=400)
        config = panel_form.save(commit=False)
        
        template_id = fd.get("evaluation_template")
        config.evaluation_template = EvaluationTemplate.objects.filter(id=template_id, event=event).first() if template_id else None
        
        config.save()

        # Update Users: Wipe and Replace
        existing_users = fd.getlist("existing_users[]")
        config.juries.clear()
        if existing_users:
            users_to_add = CustomUser.objects.filter(id__in=[int(u) for u in existing_users])
            config.juries.add(*users_to_add)

        # Handle Invited Users
        submitted_invited_emails = [email.lower() for email in fd.getlist("invited_users[]")]
        existing_invitations = UserInvitation.objects.filter(
            context_model=ContentType.objects.get_for_model(JuryPanelConfiguration), 
            context_object_id=config.id, 
            purpose="Jury Panel Member", 
            accepted=False
        )
        
        # 1. Revoke invites that are no longer in the submitted list
        invites_to_revoke = existing_invitations.exclude(email__in=submitted_invited_emails)
        invites_to_revoke.delete()

        # 2. Send invites to newly added emails
        existing_emails = list(existing_invitations.values_list('email', flat=True))
        new_invites_to_send = [e for e in submitted_invited_emails if e not in existing_emails]

        if new_invites_to_send:
            send_onboarding_invitations(new_invites_to_send, event, JuryPanelConfiguration, config.id, "Jury Panel Member")

        return redirect(reverse('jury_panel_list', kwargs={"uuid": event.uuid, "event_name": event.event_name}))

    templates = EvaluationTemplate.objects.filter(event = event)
    
    # Passing existing data for pre-population
    juries_data = [
        {"id": user.id, "name": user.get_full_name() or f"{user.first_name} {user.last_name}".strip(), "email": user.email}
        for user in config.juries.all()
    ]
    
    invited_qs = UserInvitation.objects.filter(
        context_model=ContentType.objects.get_for_model(JuryPanelConfiguration), 
        context_object_id=config.id, 
        purpose="Jury Panel Member", 
        accepted=False
    )
    invited_data = [{"email": inv.email} for inv in invited_qs]

    context = {
        "event": event,
        "config": config,
        "templates": templates,
        "juries_data_json": juries_data,
        "invited_data_json": invited_data,
    }
    return render(request, "orchestrate/edit_jury_configuration.html", context)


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
            config.delete()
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
        template_name = request.POST.get("template_name")
        criteria_data_str = request.POST.get("criteria_data", "[]")
        try:
            criteria_data = json.loads(criteria_data_str)
        except json.JSONDecodeError:
            criteria_data = []


        # Create the template
        template = EvaluationTemplate.objects.create(
            event=event,
            template_name=template_name,
            creator=request.user
        )

        # Bulk create evaluation criteria and assign them
        if criteria_data:
            new_criteria = [
                EvaluationCriteria(
                    criteria_title=c.get("title", ""),
                    max_score=int(c.get("max_score", 10)),
                    weightage=float(c.get("weightage", 1.0)),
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

    if request.method == "POST":
        template.template_name = request.POST.get("template_name")
        template.save()

        criteria_data_str = request.POST.get("criteria_data", "[]")
        try:
            criteria_data = json.loads(criteria_data_str)
        except json.JSONDecodeError:
            criteria_data = []

        try:
            criteria_data = json.loads(request.POST.get("criteria_data", "[]"))
        except json.JSONDecodeError:
            return HttpResponse("Invalid criteria data.", status=400)
        retained_ids = []
        for row in criteria_data:
            criteria_id = row.get("id")
            try:
                values = {
                    "criteria_title": row.get("title", "").strip(),
                    "max_score": int(row.get("max_score", 10)),
                    "weightage": float(row.get("weightage", 1.0)),
                }
            except (TypeError, ValueError, AttributeError):
                return HttpResponse("Criteria values are invalid.", status=400)
            if not values["criteria_title"] or values["max_score"] < 1 or values["weightage"] <= 0:
                return HttpResponse("Criteria values are invalid.", status=400)
            if criteria_id:
                criterion = get_object_or_404(template.criteria, pk=criteria_id)
                for field, value in values.items():
                    setattr(criterion, field, value)
                criterion.save()
            else:
                criterion = EvaluationCriteria.objects.create(**values, creator=request.user)
                template.criteria.add(criterion)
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
    print(existing_criteria)

    return render(request, "orchestrate/edit_evaluation_template.html", {
        "event": event,
        "template": template,
        "existing_criteria": existing_criteria
    })

@login_required
@has_event_access
@can_delete_es_module(module_name="jurypanelconfiguration")
@require_POST
def delete_evaluation_template(request, uuid, event_name, template_id):
    event = get_object_or_404(Event, uuid=uuid)
    template = get_object_or_404(EvaluationTemplate, id=template_id, event=event)
    
    if request.method == "POST":
        # Delete criteria explicitly as chosen
        try:
            template.criteria.all().delete()
            template.delete()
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
            config.delete()
            messages.success(request, "Team configuration deleted successfully.")
        except ProtectedError:
            regconfigs = ",".join(list(config.registrationconfiguration_set.all().values_list("round__round_name" ,flat=True)))
            messages.error(request, f"Cannot Delete Team Configuration {config.team_configuration_name}, as it is actively linked to registration configuration of round(s) {regconfigs} ")

    return redirect(reverse(
        "team_configuration_list",
        kwargs={"uuid": event.uuid, "event_name": event.event_name},
    ))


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
    eligible_rounds_ids = request.permission_service.eligible_round_per_module("filesubmissionmanager", uuid)
    eligible_rounds = EventRound.objects.filter(
        id__in=eligible_rounds_ids, track__event=event
    ).select_related("track")

    if request.method == "POST":
        fd = request.POST
        round_obj = eligible_rounds.get(id=fd.get("round_id"))

        manager = FileSubmissionManager.objects.create(
            round=round_obj,
            context=fd.get("context", ""),
            description="",
            creator=request.user,
        )

        # Process file configuration entries serialized as JSON array
        file_configs_str = fd.get("file_configs_data", "[]")
        try:
            file_configs = json.loads(file_configs_str)
        except json.JSONDecodeError:
            file_configs = []

        for fc in file_configs:
            mime_list = fc.get("file_mime", [])
            FileSubmissionConfiguration.objects.create(
                file_submission_manager=manager,
                file_name=fc.get("file_name", ""),
                file_description=fc.get("file_description", ""),
                file_mime=json.dumps(mime_list),
                max_file_size=fc.get("max_file_size", 0),
                upload_window_start=fc.get("upload_window_start"),
                upload_window_end=fc.get("upload_window_end"),
                creator=request.user,
            )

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

    if request.method == "POST":
        fd = request.POST

        manager.context = fd.get("context", "")
        manager.description = fd.get("description", "")
        manager.save()

        file_configs_str = fd.get("file_configs_data", "[]")
        try:
            file_configs = json.loads(file_configs_str)
            if not isinstance(file_configs, list):
                raise ValueError
        except (json.JSONDecodeError, ValueError):
            return HttpResponse("Invalid file configuration data.", status=400)

        retained_ids = []
        for fc in file_configs:
            mime_value = fc.get("file_mime", [])
            form_data = {
                "file_name": fc.get("file_name", ""),
                "file_description": fc.get("file_description", ""),
                "file_mime": mime_value if isinstance(mime_value, str) else json.dumps(mime_value),
                "max_file_size": fc.get("max_file_size", 0),
                "upload_window_start": fc.get("upload_window_start"),
                "upload_window_end": fc.get("upload_window_end"),
            }
            row_id = fc.get("id")
            row = get_object_or_404(manager.file_requirements, pk=row_id) if row_id else None
            form = FileSubmissionConfigurationForm(form_data, instance=row)
            if not form.is_valid():
                return HttpResponse("Invalid file configuration values.", status=400)
            row = form.save(commit=False)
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

    if request.method == "POST":
        try:
            manager.delete()
            messages.success(request, "File Submission Configuration deleted successfully.")
        except ProtectedError:
            messages.error(request, f"Cannot delete this File Submission Configuration as it is linked to other records.")

    return redirect(reverse(
        "file_submission_list",
        kwargs={"uuid": event.uuid, "event_name": event.event_name},
    ))
