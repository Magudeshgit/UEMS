from django.contrib.auth.models import Group

from identity.models import (
    CustomUser,
    Department,
    ExternalStudentProfile,
    FacultyProfile,
    StudentProfile,
    YearOfStudy,
)


def make_user(email="person@example.test", *, profile=None, **fields):
    department, _ = Department.objects.get_or_create(
        name="Test Department", dept_pseudo="TEST"
    )
    year, _ = YearOfStudy.objects.get_or_create(name="Test Year")
    user = CustomUser.objects.create_user(
        email=email,
        password="test-password-123",
        first_name=fields.pop("first_name", "Test"),
        last_name=fields.pop("last_name", "User"),
        contact=fields.pop("contact", "5555555555"),
        gender=fields.pop("gender", "male"),
        internal_member=profile != "external",
        **fields,
    )

    if profile == "internal":
        StudentProfile.objects.create(
            user=user,
            year_of_study=year,
            register_number="TST0001",
            department=department,
        )
    elif profile == "external":
        ExternalStudentProfile.objects.create(
            user=user,
            year_of_study=year,
            register_number="TST0002",
            department=department,
            state="Test State",
            institution_name="Test Institution",
        )
    elif profile == "faculty":
        FacultyProfile.objects.create(
            user=user,
            designation="Assistant Professor",
            department=department,
            name_prefix="dr",
        )
    elif profile is not None:
        raise ValueError(f"Unknown profile type: {profile}")

    return user


def make_delegate(email="delegate@example.test", *, event=None, code_name="read_event"):
    from django.contrib.contenttypes.models import ContentType

    from identity.models import AccessControl
    from provision.models import Event

    user = make_user(email=email)
    group, _ = Group.objects.get_or_create(name="organizer")
    user.groups.add(group)
    if event is not None:
        AccessControl.objects.create(
            user=user,
            event=event,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=event.pk,
            code_name=code_name,
        )
    return user
