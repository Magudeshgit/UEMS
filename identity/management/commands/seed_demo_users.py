from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from identity.models import (
    AccessControl, CustomUser, Department, ExternalStudentProfile, FacultyProfile,
    StudentProfile, YearOfStudy,
)
from provision.models import (
    Event, EventRound, EventTrack, JuryPanelConfiguration, RegistrationConfiguration,
    TeamConfiguration,
)


PASSWORD = "Uems-Demo!2026-Local"
ACCOUNTS = (
    ("admin.demo@uems.local", "Platform", "Admin", "admin"),
    ("creator.demo@uems.local", "Event", "Creator", "creator"),
    ("delegate.demo@uems.local", "Limited", "Delegate", "delegate"),
    ("juror.demo@uems.local", "Demo", "Juror", "juror"),
    ("student.demo@uems.local", "Internal", "Student", "internal"),
    ("external.demo@uems.local", "External", "Student", "external"),
    ("faculty.demo@uems.local", "Demo", "Faculty", "faculty"),
)


class Command(BaseCommand):
    help = "Create local demo accounts for each UEMS authorization level (DEBUG only)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo_users is available only when DEBUG=True.")

        users = {}
        for index, (email, first_name, last_name, role) in enumerate(ACCOUNTS):
            user, _ = CustomUser.objects.get_or_create(
                email=email,
                defaults={
                    "first_name": first_name, "last_name": last_name,
                    "contact": f"555000{index:04d}", "gender": "male",
                    "internal_member": role != "external",
                },
            )
            user.first_name = first_name
            user.last_name = last_name
            user.set_password(PASSWORD)
            if role == "admin":
                user.is_staff = True
                user.is_superuser = True
            user.save()
            users[role] = user

        organizer_group, _ = Group.objects.get_or_create(name="organizer")
        creator_group, _ = Group.objects.get_or_create(name="event_creator")
        users["creator"].groups.add(organizer_group, creator_group)
        users["delegate"].groups.add(organizer_group)

        department, _ = Department.objects.get_or_create(
            name="Demo Department", dept_pseudo="DEMO",
        )
        year, _ = YearOfStudy.objects.get_or_create(name="Demo Year")
        StudentProfile.objects.get_or_create(
            user=users["internal"], defaults={"department": department, "year_of_study": year,
                                               "register_number": "DEMO0001"},
        )
        ExternalStudentProfile.objects.get_or_create(
            user=users["external"], defaults={"department": department, "year_of_study": year,
                "register_number": "DEMO0002", "state": "Demo State", "institution_name": "Demo College"},
        )
        FacultyProfile.objects.get_or_create(
            user=users["faculty"], defaults={"department": department,
                "designation": "Assistant Professor", "name_prefix": "dr"},
        )

        now = timezone.now()
        event, _ = Event.objects.get_or_create(
            event_name="Demo Authorization Event", creator=users["creator"],
            defaults={"event_start": now + timedelta(days=2), "event_end": now + timedelta(days=30),
                      "event_venue": "Demo Hall", "event_generic": "EXECUTION",
                      "organizer_name": "UEMS Demo", "status": "PUBLISHED"},
        )
        if event.status != "PUBLISHED":
            event.status = "PUBLISHED"
            event.save(update_fields=["status"])
        track = event.tracks.first() or EventTrack.objects.create(
            event=event, track_name="Demo Track", creator=users["creator"], default_track=True,
        )
        round_obj = track.rounds.first() or EventRound.objects.create(
            track=track, round_name="Demo Round", round_generic="PUBLIC", round_mode="OFFLINE",
            round_start=event.event_start, round_end=event.event_end, round_venue=event.event_venue,
            creator=users["creator"], default_round=True,
        )
        team_config, _ = TeamConfiguration.objects.get_or_create(
            event=event, team_configuration_name="Demo Teams",
            defaults={"min_team_size": 2, "max_team_size": 4, "creator": users["creator"]},
        )
        RegistrationConfiguration.objects.update_or_create(
            round=round_obj,
            defaults={"registration_start": now - timedelta(days=1),
                "registration_end": now + timedelta(days=20), "max_participants": 100,
                "team_configuration": team_config, "allow_internal_registration": True,
                "allow_external_registration": True, "allow_faculty_registration": True,
                "creator": users["creator"]},
        )
        panel, _ = JuryPanelConfiguration.objects.get_or_create(
            round=round_obj, defaults={"jury_panel_name": "Demo Jury",
                "judging_window_start": event.event_start, "judging_window_end": event.event_end,
                "creator": users["creator"]},
        )
        panel.juries.add(users["juror"])

        showcase_events = (
            ("Demo Robotics Challenge", "Robotics, Technology", 4, True),
            ("Demo Arts Week", "Arts, Culture", 8, True),
            ("Demo Startup Studio", "Innovation, Entrepreneurship", 12, False),
            ("Demo Community Forum", "Community, Service", 18, True),
        )
        for name, tags, start_offset, registration_open in showcase_events:
            start = now + timedelta(days=start_offset)
            showcase, _ = Event.objects.get_or_create(
                event_name=name, creator=users["creator"],
                defaults={
                    "event_start": start, "event_end": start + timedelta(days=2),
                    "event_venue": "MCET Campus", "event_generic": "EXECUTION",
                    "organizer_name": "UEMS Demo Team", "event_tags": tags,
                    "event_short_description": f"A sample {tags.split(',')[0].lower()} event for exploring UEMS.",
                    "event_long_description": f"Explore the schedule and registration flow for {name}.",
                    "status": "PUBLISHED",
                },
            )
            if showcase.status != "PUBLISHED":
                showcase.status = "PUBLISHED"
                showcase.save(update_fields=["status"])
            showcase_track = showcase.tracks.first() or EventTrack.objects.create(
                event=showcase, track_name=f"{name} Track", creator=users["creator"], default_track=True,
            )
            showcase_round = showcase_track.rounds.first() or EventRound.objects.create(
                track=showcase_track, round_name="Main event", round_generic="PUBLIC",
                round_mode="OFFLINE", round_start=showcase.event_start,
                round_end=showcase.event_end, round_venue=showcase.event_venue,
                creator=users["creator"], default_round=True,
            )
            registration_start = now - timedelta(days=1) if registration_open else now + timedelta(days=2)
            RegistrationConfiguration.objects.update_or_create(
                round=showcase_round,
                defaults={
                    "registration_start": registration_start,
                    "registration_end": max(registration_start + timedelta(days=5), start - timedelta(days=1)),
                    "max_participants": 80,
                    "allow_internal_registration": True,
                    "allow_external_registration": True,
                    "allow_faculty_registration": True,
                    "creator": users["creator"],
                },
            )

        grants = (
            (Event, event.pk, "read_event_config"),
            (RegistrationConfiguration, round_obj.pk, "read_registration_config"),
            (TeamConfiguration, event.pk, "read_team_configuration"),
            (TeamConfiguration, event.pk, "update_team_configuration"),
        )
        for model, object_id, code_name in grants:
            AccessControl.objects.get_or_create(
                user=users["delegate"], event=event,
                content_type=ContentType.objects.get_for_model(model), object_id=object_id,
                code_name=code_name, defaults={"granted_by": users["creator"]},
            )

        self.stdout.write(self.style.SUCCESS("Demo authorization accounts are ready."))
        self.stdout.write(f"Shared password: {PASSWORD}")
        for email, _, _, role in ACCOUNTS:
            self.stdout.write(f"{role}: {email}")
        self.stdout.write("Anonymous: no account; browse published event pages while signed out.")
        self.stdout.write("Sample event artwork is served from static/images/demo-posters/.")
