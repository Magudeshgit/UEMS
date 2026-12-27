from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import AttendanceLog
from provision.models import AttendanceConfiguration, Cohort, RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class Phase5ManualJourneyTests(TestCase):
    def test_cohort_restricted_registration_then_staff_check_in_and_out(self):
        owner = make_user("p5-journey-owner@example.test")
        participant = make_user("p5-journey-participant@example.test", profile="internal", verified=True)
        event = make_event(owner, name="Phase 5 Journey")
        event.status = "PUBLISHED"
        event.save(update_fields=["status"])
        round_obj = make_round(event)
        cohort = Cohort.objects.create(cohort_name="Allowed", creator=owner)
        cohort.members.add(participant)
        registration = RegistrationConfiguration.objects.create(
            round=round_obj, registration_start=timezone.now() - timedelta(hours=1),
            registration_end=timezone.now() + timedelta(hours=1), max_participants=10,
        )
        registration.only_cohort_registration.add(cohort)
        now = timezone.now()
        attendance = AttendanceConfiguration.objects.create(
            round=round_obj, configuration_name="Door", attendance_window_start=now - timedelta(hours=1),
            attendance_window_close=now + timedelta(hours=1), creator=owner,
        )
        self.client.force_login(participant)
        response = self.client.post(reverse("register_individual", kwargs={"round_id": round_obj.pk}))
        self.assertEqual(response.status_code, 201)
        self.client.force_login(owner)
        marking_url = reverse("attendance_marking", kwargs={
            "uuid": event.uuid, "event_name": event.event_name, "round_id": round_obj.pk,
        })
        marking_page = self.client.get(marking_url)
        self.assertEqual(marking_page.status_code, 200)
        self.assertContains(marking_page, participant.email)
        mark_url = reverse("attendance_mark", kwargs={
            "uuid": event.uuid, "event_name": event.event_name, "round_id": round_obj.pk,
        })
        response = self.client.post(mark_url, {"action": "check_in", "user_id": participant.pk})
        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(AttendanceLog.objects.get(attendance_configuration=attendance, user=participant).check_in)
        response = self.client.post(mark_url, {"action": "check_out", "user_id": participant.pk})
        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(AttendanceLog.objects.get(attendance_configuration=attendance, user=participant).check_out)
