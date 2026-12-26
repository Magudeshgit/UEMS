from io import StringIO

from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings

from identity.models import AccessControl, CustomUser, StudentProfile, ExternalStudentProfile, FacultyProfile
from provision.models import Event, JuryPanelConfiguration, TeamConfiguration


class SeedDemoUsersTests(TestCase):
    @override_settings(DEBUG=True)
    def test_seed_creates_role_accounts_and_is_idempotent(self):
        call_command("seed_demo_users", stdout=StringIO())
        first_count = CustomUser.objects.count()
        call_command("seed_demo_users", stdout=StringIO())
        self.assertEqual(CustomUser.objects.count(), first_count)

        admin = CustomUser.objects.get(email="admin.demo@uems.local")
        creator = CustomUser.objects.get(email="creator.demo@uems.local")
        delegate = CustomUser.objects.get(email="delegate.demo@uems.local")
        juror = CustomUser.objects.get(email="juror.demo@uems.local")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(creator.groups.filter(name="event_creator").exists())
        self.assertTrue(delegate.groups.filter(name="organizer").exists())
        self.assertTrue(AccessControl.objects.filter(user=delegate, code_name="update_team_configuration").exists())
        self.assertTrue(JuryPanelConfiguration.objects.filter(juries=juror).exists())
        self.assertEqual(StudentProfile.objects.count(), 1)
        self.assertEqual(ExternalStudentProfile.objects.count(), 1)
        self.assertEqual(FacultyProfile.objects.count(), 1)
        self.assertTrue(TeamConfiguration.objects.exists())
        self.assertTrue(Event.objects.exists())

    @override_settings(DEBUG=False)
    def test_command_refuses_non_debug_settings(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo_users", stdout=StringIO())
