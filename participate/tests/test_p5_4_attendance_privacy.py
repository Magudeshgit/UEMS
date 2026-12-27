from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import AttendanceLog, Registration, RegistrationMember
from provision.models import AttendanceConfiguration
from provision.tests.factories import make_event, make_round


class AttendancePrivacyTests(TestCase):
    def test_dashboard_displays_only_the_signed_in_users_attendance(self):
        owner = make_user("p5-private-owner@example.test")
        user = make_user("p5-private-user@example.test")
        other = make_user("p5-private-other@example.test")
        round_obj = make_round(make_event(owner, name="Private records"))
        config = AttendanceConfiguration.objects.create(
            round=round_obj, configuration_name="Door", attendance_window_start=timezone.now() - timedelta(hours=1),
            attendance_window_close=timezone.now() + timedelta(hours=1), creator=owner,
        )
        mine = Registration.objects.create(round=round_obj, registrar=user)
        theirs = Registration.objects.create(round=round_obj, registrar=other)
        RegistrationMember.objects.create(registration=mine, round=round_obj, user=user)
        RegistrationMember.objects.create(registration=theirs, round=round_obj, user=other)
        AttendanceLog.objects.create(attendance_configuration=config, registration=mine, user=user, check_in=timezone.now())
        AttendanceLog.objects.create(attendance_configuration=config, registration=theirs, user=other, check_in=timezone.now())
        self.client.force_login(user)
        response = self.client.get(reverse("participant_dashboard"))
        self.assertContains(response, "My attendance")
        self.assertEqual(list(response.context["attendance_logs"].values_list("user_id", flat=True)), [user.pk])
        self.assertNotContains(response, other.email)
