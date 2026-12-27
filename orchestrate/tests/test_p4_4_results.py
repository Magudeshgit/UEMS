from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from identity.tests.factories import make_delegate, make_user
from orchestrate.models import ProgressionState, ResultPublicationAudit
from orchestrate.services.results import apply_top_n, publish_results, set_progression, unpublish_results
from participate.models import Registration, RegistrationMember
from provision.models import RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class ResultPublicationTests(TestCase):
    def setUp(self):
        self.owner = make_user("p44-owner@example.test")
        self.user1 = make_user("p44-user1@example.test", profile="internal")
        self.user2 = make_user("p44-user2@example.test", profile="internal")
        self.event = make_event(self.owner, name="P4.4 Results")
        self.delegate = make_delegate("p44-delegate@example.test", event=self.event, code_name="update_jury_panel")
        self.round = make_round(self.event)
        self.next_round = make_round(self.event, name="Progressive Round", round_generic="PROGRESSIVE", previous_round=self.round)
        self.registration1 = self.registration(self.user1)
        self.registration2 = self.registration(self.user2)
        self.config = RegistrationConfiguration.objects.create(
            round=self.next_round, registration_start=timezone.now() - timedelta(minutes=2),
            registration_end=timezone.now() + timedelta(days=1), allow_internal_registration=True,
        )

    def registration(self, user):
        registration = Registration.objects.create(round=self.round, registrar=user)
        RegistrationMember.objects.create(registration=registration, round=self.round, user=user)
        return registration

    def test_status_requires_round_member_and_creator(self):
        outsider = make_user("p44-outsider@example.test")
        with self.assertRaises(PermissionDenied):
            set_progression(self.owner, self.registration1, self.round, "QUALIFIED", outsider)
        with self.assertRaises(PermissionDenied):
            set_progression(self.delegate, self.registration1, self.round, "QUALIFIED", self.user1)
        with self.assertRaises(ValidationError):
            set_progression(self.owner, self.registration1, self.round, "PENDING", self.user1)
        self.assertFalse(ProgressionState.objects.exists())

    def test_top_n_includes_cutoff_ties_and_records_attested_members(self):
        statuses = apply_top_n(self.owner, self.round, 1, {
            self.registration1.pk: self.user1.pk,
            self.registration2.pk: self.user2.pk,
        }, rankings=[
            {"registration": self.registration1, "rank": 1, "score": 90},
            {"registration": self.registration2, "rank": 1, "score": 90},
        ])
        self.assertEqual({state.status for state in statuses}, {"QUALIFIED"})
        self.assertEqual({state.attested_member_id for state in statuses}, {self.user1.pk, self.user2.pk})

    def test_publish_notifies_and_delegate_cannot_publish_or_unpublish(self):
        with self.assertRaisesMessage(ValidationError, "Every confirmed registration"):
            publish_results(self.owner, self.round)
        set_progression(self.owner, self.registration1, self.round, "QUALIFIED", self.user1)
        set_progression(self.owner, self.registration2, self.round, "ELIMINATED", self.user2)
        from unittest.mock import patch
        with patch("orchestrate.services.results.notify") as notify:
            publish_results(self.owner, self.round)
        self.assertEqual(notify.call_count, 2)
        self.round.refresh_from_db()
        self.assertIsNotNone(self.round.results_published_at)
        with self.assertRaises(PermissionDenied):
            publish_results(self.delegate, self.round)
        with self.assertRaises(PermissionDenied):
            unpublish_results(self.delegate, self.round)
        unpublish_results(self.owner, self.round)
        self.round.refresh_from_db()
        self.assertIsNone(self.round.results_published_at)
        self.assertTrue(ResultPublicationAudit.objects.filter(
            round=self.round, action=ResultPublicationAudit.Action.UNPUBLISHED,
        ).exists())
