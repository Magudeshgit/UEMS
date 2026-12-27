from django.test import TestCase
from django.urls import reverse

from identity.models import Notification
from identity.tests.factories import make_user


class PhaseSixNotificationTests(TestCase):
    def setUp(self):
        self.user = make_user("p6-note-user@example.test")
        self.other = make_user("p6-note-other@example.test")
        self.mine = Notification.objects.create(
            user=self.user, recipient_email=self.user.email, template="", context={"subject": "Mine", "text": "Hello"},
            dedupe_key="p6-mine",
        )
        self.theirs = Notification.objects.create(
            user=self.other, recipient_email=self.other.email, template="", context={"subject": "Private", "text": "Secret"},
            dedupe_key="p6-theirs",
        )

    def test_list_and_bell_count_show_only_own_notifications(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("notification_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mine")
        self.assertNotContains(response, "Private")
        self.assertEqual(response.context["unread_count"], 1)

    def test_cannot_read_or_mark_another_users_notification(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("notification_mark_read", kwargs={"notification_id": self.theirs.pk}))
        self.assertEqual(response.status_code, 404)
        response = self.client.get(reverse("notification_detail", kwargs={"notification_id": self.theirs.pk}))
        self.assertEqual(response.status_code, 404)
        self.theirs.refresh_from_db()
        self.assertIsNone(self.theirs.read_at)

    def test_owner_can_mark_notification_read_and_dashboard_badge_decrements(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("notification_mark_read", kwargs={"notification_id": self.mine.pk}))
        self.assertEqual(response.status_code, 302)
        self.mine.refresh_from_db()
        self.assertIsNotNone(self.mine.read_at)
        page = self.client.get(reverse("notification_list"))
        self.assertEqual(page.context["unread_count"], 0)
