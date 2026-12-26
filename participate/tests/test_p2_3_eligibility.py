from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from identity.models import Department, YearOfStudy
from identity.tests.factories import make_user
from participate.models import Registration, RegistrationMember
from provision.models import Cohort, RegistrationConfiguration, RegistrationScopeMap
from provision.tests.factories import make_round


class EligibilityServiceTests(TestCase):
    def setUp(self):
        self.owner = make_user("p23-owner@example.test")
        self.round = make_round(creator=self.owner)
        self.config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(hours=1),
            registration_end=timezone.now() + timedelta(hours=1), allow_internal_registration=True,
            allow_external_registration=True, allow_faculty_registration=True,
        )
        self.internal = make_user("p23-internal@example.test", profile="internal")
        self.external = make_user("p23-external@example.test", profile="external")
        self.faculty = make_user("p23-faculty@example.test", profile="faculty")

    def eligibility(self, who):
        from participate.services.registration import eligibility
        return eligibility(who, self.round)

    def test_allowed_user_types_and_closed_registration_edges(self):
        for user in (self.internal, self.external, self.faculty):
            with self.subTest(user=user.email):
                self.assertTrue(self.eligibility(user).allowed)
        self.config.registration_end = timezone.now()
        self.config.save(update_fields=["registration_end"])
        result = self.eligibility(self.internal)
        self.assertFalse(result.allowed)
        self.assertEqual(result.reason, "Registration is closed.")

    def test_scope_rows_restrict_department_and_year_but_empty_scope_allows_category(self):
        dept = Department.objects.get(name="Test Department")
        year = YearOfStudy.objects.get(name="Test Year")
        RegistrationScopeMap.objects.create(
            registration_config=self.config, scope_type="MCET Student", department=dept, year_of_study=year,
        )
        self.assertTrue(self.eligibility(self.internal).allowed)
        other_dept = Department.objects.create(name="Other", dept_pseudo="OT")
        outsider = make_user("p23-other-dept@example.test", profile="internal")
        outsider.studentprofile.department = other_dept
        outsider.studentprofile.save(update_fields=["department"])
        self.assertFalse(self.eligibility(outsider).allowed)
        self.assertTrue(self.eligibility(self.external).allowed)
        other_year = YearOfStudy.objects.create(name="Other Year")
        wrong_year = make_user("p23-other-year@example.test", profile="internal")
        wrong_year.studentprofile.year_of_study = other_year
        wrong_year.studentprofile.save(update_fields=["year_of_study"])
        self.assertFalse(self.eligibility(wrong_year).allowed)

    def test_cohort_restriction_overrides_department_scope(self):
        dept = Department.objects.get(name="Test Department")
        RegistrationScopeMap.objects.create(
            registration_config=self.config, scope_type="MCET Student", department=dept,
        )
        cohort = Cohort.objects.create(cohort_name="Eligible", creator=self.owner)
        cohort.members.add(self.external)
        self.config.only_cohort_registration.add(cohort)
        self.assertTrue(self.eligibility(self.external).allowed)
        self.assertFalse(self.eligibility(self.internal).allowed)

    def test_upcoming_window_and_unknown_email_are_refused(self):
        self.config.registration_start = timezone.now() + timedelta(minutes=2)
        self.config.save(update_fields=["registration_start"])
        result = self.eligibility(self.internal)
        self.assertFalse(result.allowed)
        self.assertEqual(result.reason, "Registration has not opened yet.")
        unknown = self.eligibility("p23-unknown@example.test")
        self.assertFalse(unknown.allowed)
        self.assertEqual(unknown.reason, "Create an account before registering.")

    def test_existing_registration_or_membership_blocks_second_registration(self):
        registration = Registration.objects.create(round=self.round, registrar=self.internal)
        self.assertFalse(self.eligibility(self.internal).allowed)
        other = make_user("p23-member@example.test", profile="internal")
        RegistrationMember.objects.create(registration=registration, round=self.round, user=other)
        self.assertFalse(self.eligibility(other).allowed)
