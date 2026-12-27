from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from participate.models import AttendanceLog, Registration, RegistrationMember
from participate.services.attendance import check_in, check_out
from provision.models import AttendanceConfiguration
from identity.tests.factories import make_user
from provision.tests.factories import make_event, make_round


class AttendanceServiceTests(TestCase):
    def setUp(self):
        self.owner = make_user("p5-owner@example.test")
        self.member = make_user("p5-member@example.test")
        self.other = make_user("p5-other@example.test")
        self.event = make_event(self.owner)
        self.round = make_round(self.event)
        self.registration = Registration.objects.create(round=self.round, registrar=self.member)
        RegistrationMember.objects.create(registration=self.registration, round=self.round, user=self.member)
        now = timezone.now()
        self.config = AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Attendance",
            attendance_window_start=now - timedelta(hours=1),
            attendance_window_close=now + timedelta(hours=1), creator=self.owner,
        )

    def test_check_in_requires_confirmed_member_and_rejects_duplicate(self):
        with self.assertRaises(ValidationError):
            check_in(self.config.pk, self.round.pk, self.other.pk)
        log = check_in(self.config.pk, self.round.pk, self.member.pk)
        self.assertEqual(log.registration, self.registration)
        with self.assertRaises(ValidationError):
            check_in(self.config.pk, self.round.pk, self.member.pk)

    def test_configuration_lookup_is_scoped_to_the_requested_round(self):
        other_round = make_round(self.event)
        with self.assertRaises(ValidationError):
            check_in(self.config.pk, other_round.pk, self.member.pk)

    def test_check_in_window_and_manual_override(self):
        self.config.attendance_window_start = timezone.now() + timedelta(hours=2)
        self.config.attendance_window_close = timezone.now() + timedelta(hours=3)
        self.config.save()
        with self.assertRaises(ValidationError):
            check_in(self.config.pk, self.round.pk, self.member.pk)
        self.config.manual_override = True
        self.config.save()
        self.assertIsNotNone(check_in(self.config.pk, self.round.pk, self.member.pk))

    def test_check_out_requires_check_in_and_must_be_later(self):
        with self.assertRaises(ValidationError):
            check_out(self.config.pk, self.round.pk, self.member.pk, at=timezone.now() - timedelta(days=1))
        log = check_in(self.config.pk, self.round.pk, self.member.pk)
        with self.assertRaises(ValidationError):
            check_out(self.config.pk, self.round.pk, self.member.pk, at=log.check_in)
        updated = check_out(self.config.pk, self.round.pk, self.member.pk, at=log.check_in + timedelta(minutes=5))
        self.assertEqual(updated.check_out, log.check_in + timedelta(minutes=5))
