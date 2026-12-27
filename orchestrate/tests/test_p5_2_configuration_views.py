from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType

from identity.models import AccessControl
from identity.tests.factories import make_user
from provision.models import AttendanceConfiguration, Cohort, RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class Phase5ConfigurationViewsTests(TestCase):
    def setUp(self):
        self.owner = make_user("p5-view-owner@example.test")
        self.other = make_user("p5-view-other@example.test")
        self.event = make_event(self.owner, name="Phase 5")
        self.round = make_round(self.event)

    def test_owner_can_create_cohort_and_import_users_but_other_user_is_denied(self):
        self.client.force_login(self.owner)
        url = reverse("cohort_create", kwargs={"uuid": self.event.uuid, "event_name": self.event.event_name})
        response = self.client.post(url, {"cohort_name": "Invited", "cohort_description": ""})
        self.assertEqual(response.status_code, 302)
        cohort = Cohort.objects.get(creator=self.owner)
        self.client.force_login(self.other)
        denied = self.client.post(reverse("cohort_update", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "cohort_id": cohort.pk,
        }), {"action": "save", "cohort_name": "Stolen"})
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(cohort.cohort_name, "Invited")

    def test_attendance_configuration_is_round_scoped_and_date_validated(self):
        self.client.force_login(self.owner)
        url = reverse("attendance_configure", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk,
        })
        response = self.client.post(url, {
            "configuration_name": "Door", "attendance_window_start": self.round.round_start,
            "attendance_window_close": self.round.round_start - timedelta(minutes=1),
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AttendanceConfiguration.objects.filter(round=self.round).exists())
        response = self.client.post(url, {
            "configuration_name": "Door", "attendance_window_start": self.round.round_start - timedelta(minutes=1),
            "attendance_window_close": self.round.round_end,
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AttendanceConfiguration.objects.filter(round=self.round).exists())
        response = self.client.post(url, {
            "configuration_name": "Door", "attendance_window_start": self.round.round_start,
            "attendance_window_close": self.round.round_end + timedelta(minutes=1),
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AttendanceConfiguration.objects.filter(round=self.round).exists())

    def test_other_user_cannot_view_attendance_configuration(self):
        config = AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Door", attendance_window_start=timezone.now(),
            attendance_window_close=timezone.now() + timedelta(hours=1), creator=self.owner,
        )
        self.client.force_login(self.other)
        response = self.client.get(reverse("attendance_marking", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk,
        }))
        self.assertEqual(response.status_code, 403)

    def test_unauthorized_posts_cannot_create_delete_or_mark_attendance(self):
        self.client.force_login(self.other)
        configure_url = reverse("attendance_configure", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk,
        })
        denied_create = self.client.post(configure_url, {
            "configuration_name": "Door", "attendance_window_start": self.round.round_start,
            "attendance_window_close": self.round.round_end,
        })
        self.assertEqual(denied_create.status_code, 403)
        config = AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Door", attendance_window_start=timezone.now(),
            attendance_window_close=timezone.now() + timedelta(hours=1), creator=self.owner,
        )
        update_url = reverse("attendance_configure", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk,
        })
        denied_update = self.client.post(update_url, {
            "configuration_name": "Tampered", "attendance_window_start": self.round.round_start,
            "attendance_window_close": self.round.round_end,
        })
        self.assertEqual(denied_update.status_code, 403)
        config.refresh_from_db()
        self.assertEqual(config.configuration_name, "Door")
        delete_url = reverse("attendance_delete", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk,
        })
        mark_url = reverse("attendance_mark", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk,
        })
        self.assertEqual(self.client.post(delete_url).status_code, 403)
        self.assertEqual(self.client.post(mark_url, {"action": "bulk_check_in", "user_ids": ["1"]}).status_code, 403)
        self.assertTrue(AttendanceConfiguration.objects.filter(pk=config.pk).exists())

    def test_delegate_sees_only_read_authorized_rounds_and_not_write_actions(self):
        delegate = make_user("p5-view-delegate@example.test")
        other_round = make_round(self.event)
        visible = AttendanceConfiguration.objects.create(
            round=self.round, configuration_name="Visible", attendance_window_start=timezone.now(),
            attendance_window_close=timezone.now() + timedelta(hours=1), creator=self.owner,
        )
        hidden = AttendanceConfiguration.objects.create(
            round=other_round, configuration_name="Hidden", attendance_window_start=timezone.now(),
            attendance_window_close=timezone.now() + timedelta(hours=1), creator=self.owner,
        )
        AccessControl.objects.create(
            user=delegate, event=self.event, content_type=ContentType.objects.get_for_model(AttendanceConfiguration),
            object_id=self.round.pk, code_name="read_attendance_configuration", granted_by=self.owner,
        )
        self.client.force_login(delegate)
        response = self.client.get(reverse("attendance_configuration", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["configs"]), [visible])
        self.assertNotContains(response, "Hidden")
        self.assertNotContains(response, reverse("attendance_configure", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name, "round_id": self.round.pk,
        }))
        self.assertTrue(AttendanceConfiguration.objects.filter(pk=hidden.pk).exists())
