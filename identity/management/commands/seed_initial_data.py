from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

from identity.models import BaseConfiguration, Department, YearOfStudy


DEPARTMENTS = (
    ("Artificial Intelligence and Data Science", "AI&DS"),
    ("Information Technology", "IT"),
)

YEARS = (
    ("First Year", r"^72762[5-6][A-za-z]{3}[0-9]{3}$"),
    ("Second Year", r"^72762[4-5][A-za-z]{3}[0-9]{3}$"),
    ("Third Year", r"^72762[3-4][A-za-z]{3}[0-9]{3}$"),
    ("Final Year", r"^72762[2-3][A-za-z]{3}[0-9]{3}$"),
)


class Command(BaseCommand):
    help = "Create the default groups and signup configuration for a fresh UEMS install."

    def handle(self, *args, **options):
        for name in ("organizer", "event_creator"):
            Group.objects.get_or_create(name=name)

        BaseConfiguration.objects.get_or_create(
            active=True,
            defaults={"configuration_name": "Default signup configuration"},
        )

        for name, pseudo in DEPARTMENTS:
            Department.objects.get_or_create(name=name, dept_pseudo=pseudo)

        for name, roll_validator in YEARS:
            YearOfStudy.objects.get_or_create(
                name=name,
                defaults={"roll_no_validator": roll_validator},
            )

        self.stdout.write(self.style.SUCCESS("Initial UEMS data is ready."))
