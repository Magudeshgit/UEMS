from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta

from identity.tests.factories import make_user
from provision.models import Cohort, RegistrationConfiguration
from provision.services.cohorts import add_cohort_emails, delete_cohort
from provision.tests.factories import make_event, make_round


class CohortServiceTests(TestCase):
    def setUp(self):
        self.owner = make_user("p5-cohort-owner@example.test")
        self.event = make_event(self.owner)
        self.round = make_round(self.event)
        self.member = make_user("p5-cohort-member@example.test")
        self.cohort = Cohort.objects.create(cohort_name="Eligible", creator=self.owner)

    def test_csv_adds_known_users_and_reports_unknown_and_duplicate_emails(self):
        report = add_cohort_emails(self.cohort, "email\nP5-cohort-member@example.test\nmissing@example.test\np5-cohort-member@example.test\n")
        self.assertEqual(report["added"], [self.member.email.casefold()])
        self.assertEqual(report["unknown"], ["missing@example.test"])
        self.assertEqual(report["duplicates"], [self.member.email.casefold()])
        self.assertTrue(self.cohort.members.filter(pk=self.member.pk).exists())

    def test_cohort_in_use_cannot_be_deleted(self):
        config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now(),
            registration_end=timezone.now() + timedelta(days=1),
        )
        config.only_cohort_registration.add(self.cohort)
        with self.assertRaises(ValidationError):
            delete_cohort(self.cohort, self.owner, self.event)
        self.assertTrue(Cohort.objects.filter(pk=self.cohort.pk).exists())

    def test_unused_cohort_can_be_deleted(self):
        delete_cohort(self.cohort, self.owner, self.event)
        self.assertFalse(Cohort.objects.filter(pk=self.cohort.pk).exists())
