from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationMember
from provision.models import (
    File, FileSubmissionConfiguration, FileSubmissionManager,
    SupportFile, SupportFileEventConfiguration,
)
from provision.tests.factories import make_round
from unittest.mock import patch


class SubmissionJourneyTests(TestCase):
    def setUp(self):
        self.owner = make_user("p8-owner@example.test")
        self.participant = make_user("p8-participant@example.test", profile="internal")
        self.round = make_round(creator=self.owner)
        self.manager = FileSubmissionManager.objects.create(
            round=self.round, context="Project files", creator=self.owner,
        )
        self.requirement = FileSubmissionConfiguration.objects.create(
            file_submission_manager=self.manager, file_name="Report", file_mime="application/pdf",
            max_file_size=2, upload_window_start=timezone.now() - timedelta(hours=1),
            upload_window_end=timezone.now() + timedelta(hours=1), creator=self.owner,
        )
        self.registration = Registration.objects.create(round=self.round, registrar=self.participant)
        RegistrationMember.objects.create(
            registration=self.registration, round=self.round, user=self.participant,
        )

    def test_participant_can_open_submission_screen_and_other_user_is_refused(self):
        url = reverse("participant_submissions", kwargs={"round_id": self.round.pk})
        self.client.force_login(self.participant)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("multipart/form-data", response.content.decode()) if "multipart/form-data" in response.content.decode() else self.assertIn("Upload submission", response.content.decode())
        self.client.force_login(make_user("p8-outsider@example.test", profile="internal"))
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_organizer_has_html_submitted_and_missing_file_list(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("round_submissions_page", kwargs={"round_id": self.round.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response["Content-Type"])
        self.assertIn("Missing", response.content.decode())


class SupportFileScreensTests(TestCase):
    def setUp(self):
        self.owner = make_user("p8-support-owner@example.test")
        self.round = make_round(creator=self.owner)
        self.file = File.objects.create(
            original_name="guide.pdf", generated_name="p8-guide", purpose="Guide",
            content_type="application/pdf", file_size=100, presence_verified=True, creator=self.owner,
        )
        self.library_item = SupportFile.objects.create(file=self.file, user=self.owner, purpose="Guide")
        self.client.force_login(self.owner)

    def test_library_and_round_attachment_are_html_journeys(self):
        library = self.client.get(reverse("support_library"))
        self.assertEqual(library.status_code, 200)
        self.assertIn("text/html", library["Content-Type"])
        attach_url = reverse("attach_support_file", kwargs={"round_id": self.round.pk})
        page = self.client.get(attach_url)
        self.assertEqual(page.status_code, 200)
        response = self.client.post(attach_url, {
            "support_file_id": self.library_item.pk,
            "restrict_registration_until_download": "on",
        }, HTTP_ACCEPT="text/html")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(SupportFileEventConfiguration.objects.filter(
            round=self.round, file=self.library_item, restrict_registration_until_download=True,
        ).exists())


class ProfileJourneyTests(TestCase):
    def test_user_can_view_and_update_basic_profile_fields(self):
        user = make_user("p8-profile@example.test", profile="internal")
        self.client.force_login(user)
        url = reverse("identity_profile")
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, {
            "first_name": "New", "last_name": "Name", "contact": "1234567890", "gender": "female",
        })
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "New")
        self.assertEqual(user.contact, "1234567890")


class RegistrationNoticeTests(TestCase):
    def test_individual_registration_queues_confirmation(self):
        from participate.services.registration import register_individual
        from provision.models import RegistrationConfiguration
        owner = make_user("p8-notice-owner@example.test")
        participant = make_user("p8-notice-participant@example.test", profile="internal")
        round_obj = make_round(creator=owner)
        RegistrationConfiguration.objects.update_or_create(
            round=round_obj,
            defaults={
                "registration_start": timezone.now() - timedelta(minutes=1),
                "registration_end": timezone.now() + timedelta(hours=1),
                "creator": owner,
            },
        )
        with patch("participate.services.registration.notify") as notify:
            result = register_individual(participant, round_obj.pk)
        self.assertTrue(result.allowed)
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[1], "identity/email/registration_notice.html")
