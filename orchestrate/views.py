from django.shortcuts import render, redirect
from django.contrib.auth.decorators import permission_required
from django.urls import reverse
from provision.models import Event, EventTrack, EventRound, RegistrationConfiguration, TeamConfiguration, RegistrationScopeMap, Cohort
from identity.models import Department, YearOfStudy
import json
from provision.fileHelper import create_files
from django.core.signing import Signer
from identity.accesscontrol import isEventCreator
from identity.models import AccessControl
from identity.decorators import *
from django.db.models import Subquery, OuterRef, Q
from django.contrib.messages import messages

@is_organizer
def dashboard(request):
    events = Event.objects.filter(
            Q(creator=request.user) |
            Q(accesscontrol__user=request.user)).distinct()
    return render(request, 'orchestrate/dashboard.html', {"my_events": events})

@is_organizer
def create_event(request):
    created_events = Event.objects.filter(creator = request.user)
    if request.method == 'POST':
        # Data pre-processing
        fileUploadedDetails = json.loads(request.POST.get('file_details'))
        file_references = create_files(fileUploadedDetails, request.user)

        print(request.POST)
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
        messages.success(request, "Event Succesfully Created")
        return redirect('orchestrate_dashboard')
    
    return render(request, 'orchestrate/create_event.html', {"created_events": created_events})

@can_update_event
def edit_event(request, uuid, event_name):
    event = Event.objects.get(uuid=uuid)
    created_events = Event.objects.filter(creator=request.user)
    
    if request.method == 'POST':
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

@is_organizer
@has_event_access
@can_create_round
def create_round(request, uuid, track_id):
    event = Event.objects.get(uuid = uuid)
    eligible_track = event.tracks.get(id=track_id)
    if request.method == "POST":
        print(request.POST)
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
            previous_round = EventRound.objects.filter(id=formData.get('previous_round_id')).first(),
            poster = file_references.get('round_poster') 
        )
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/create_round.html', {'event': event ,'track': eligible_track})

@is_organizer
@has_event_access
@can_update_round
def edit_round(request, uuid, round_id):
    event = Event.objects.get(uuid = uuid)
    round = EventRound.objects.get(id=round_id)
    if request.method == "POST":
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

        round.previous_round = EventRound.objects.filter(id=formData.get('previous_round_id')).first()
        if file_references.get('round_poster'):
            round.poster = file_references.get('round_poster')

        round.save()
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/edit_round.html', {'event': event, 'round': round})

@can_delete_round
def delete_round(request, uuid, round_id):
    event = Event.objects.get(uuid=uuid)
    round = EventRound.objects.get(id=round_id)
    round.delete()
    return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))

@can_create_track
def create_track(request, uuid):
    event = Event.objects.get(uuid = uuid)
    if request.method == "POST":
        EventTrack.objects.create(
            event = event,
            track_name = request.POST.get('track_name'),
            track_description = request.POST.get('track_description'),
            creator = request.user
        )
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/create_track.html', {'event': event})

@can_update_track
def edit_track(request, uuid, track_id):
    event = Event.objects.get(uuid=uuid)
    track = EventTrack.objects.get(id=track_id)
    if request.method == "POST":
        track.track_name = request.POST.get('track_name')
        track.track_description = request.POST.get('track_description')
        track.save()
        return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))
    return render(request, 'orchestrate/edit_track.html', {'event': event, 'track': track})

@can_delete_track
def delete_track(request, uuid, track_id):
    event = Event.objects.get(uuid=uuid)
    track = EventTrack.objects.get(id=track_id)
    track.delete()
    return redirect(reverse("event_dashboard", kwargs={"uuid": event.uuid, "event_name": event.event_name}))

@is_event_creator
def delete_event(request, uuid, event_name):
    event = Event.objects.get(uuid=uuid)
    event.delete()
    return redirect(reverse("orchestrate_dashboard"))

@has_event_access
def event_dashboard(request, uuid, event_name):
    event = Event.objects.get(uuid = uuid)
    return render(request, 'orchestrate/event_dashboard.html', {'event': event})

# Modules
@is_organizer
@is_event_creator
def manage_access(request, uuid, event_name):
    event = Event.objects.get(uuid = uuid, creator = request.user)
    user_accesses = AccessControl.objects.filter(event__creator = request.user)
    
    acts = user_accesses.exclude(content_type__model__in=["eventtrack", "event"]).distinct().values("user__first_name","user__last_name", "user__id", "object_id").annotate(
        round_name=Subquery(
            EventRound.objects.filter(id=OuterRef("object_id")).values("round_name")),
        track_name=Subquery(
            EventRound.objects.filter(id=OuterRef("object_id")).values("track__track_name")))

    delegatory_scopes = user_accesses.values("user__id", "user__first_name", "user__last_name", "user__email").distinct()

    return render(request, 'orchestrate/manage_access.html', {"event": event, "accessProvided": acts, "delegatoryScopes": delegatory_scopes})


@has_event_access
@can_read_module(module_name="registrationconfiguration")
def registration_configuration(request, uuid, event_name):
    event = Event.objects.get(uuid=uuid)
    
    reg_configs = (
        RegistrationConfiguration.objects
        .filter(round__track__event=event)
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

@has_event_access
@can_update_module(module_name="registrationconfiguration")
def edit_registration_config(request, uuid, event_name, config_id):
    event  = Event.objects.get(uuid=uuid)
    config = RegistrationConfiguration.objects.select_related(
        "round", "round__track", "team_configuration"
    ).get(id=config_id)

    # ── POST: wipe-and-replace ─────────────────────────────────────────
    if request.method == "POST":
        fd = request.POST

        # Scalar fields
        config.registration_start = fd.get("registration_start")
        config.registration_end   = fd.get("registration_end")
        config.max_participants   = fd.get("max_participants") or None
        tc_id = fd.get("team_configuration")
        config.team_configuration = (
            TeamConfiguration.objects.filter(id=tc_id).first() if tc_id else None
        )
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
        "team_configs":        TeamConfiguration.objects.filter(round__track__event=event),
        "depts":               Department.objects.all(),
        "yos":                 YearOfStudy.objects.all(),
        "scope_prefill":       json.dumps(scope_prefill),
        "cohorts":             Cohort.objects.all(),
        "selected_cohort_ids": selected_cohort_ids,
    }
    return render(request, "orchestrate/edit_registration_config.html", context)

@has_event_access
@can_create_module(module_name="registrationconfiguration")
def create_registration_config(request, uuid, event_name):
    event  = Event.objects.get(uuid=uuid)
    existing_rounds = RegistrationConfiguration.objects.filter(round__track__event=event).values("round__id")
    eligible_rounds = EventRound.objects.filter(track__event=event).exclude(id__in=Subquery(existing_rounds)).select_related("track")

    if request.method == "POST":
        fd = request.POST        
        print(fd)
        config = RegistrationConfiguration.objects.create(
            round=eligible_rounds.get(id=fd.get("round_id")),
            registration_start=fd.get("registration_start"),
            registration_end=fd.get("registration_end"),
            max_participants=fd.get("max_participants") or None,
            team_configuration=TeamConfiguration.objects.filter(id=fd.get("team_configuration")).first() if fd.get("team_configuration") else None,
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
        "team_configs":    TeamConfiguration.objects.filter(round__track__event=event),
        "depts":           Department.objects.all(),
        "yos":             YearOfStudy.objects.all(),
        "cohorts":         Cohort.objects.all(),
    }
    return render(request, "orchestrate/create_registration_config.html", context)

@can_delete_module(module_name="registrationconfiguration")
def delete_registration_config(request, uuid, event_name, config_id):
    event = Event.objects.get(uuid=uuid)
    config = RegistrationConfiguration.objects.get(id=config_id)
    config.delete()

    return redirect(reverse(
        "registration_configuration",
        kwargs={"uuid": event.uuid, "event_name": event.event_name},
    ))