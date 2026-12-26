from django.db import IntegrityError, transaction
from django.test import TestCase

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationInvite, RegistrationMember, RegistrationRequest
from provision.tests.factories import make_round


class RegistrationModelConstraintTests(TestCase):
    def setUp(self):
        self.leader = make_user("p21-leader@example.test")
        self.member = make_user("p21-member@example.test")
        self.round = make_round()
        self.registration = Registration.objects.create(round=self.round, registrar=self.leader)
        self.request = RegistrationRequest.objects.create(
            round=self.round, leader=self.leader, team_name="Model Test Team",
        )

    def test_registration_member_is_unique_per_round_and_user(self):
        RegistrationMember.objects.create(
            registration=self.registration, round=self.round, user=self.member,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            RegistrationMember.objects.create(
                registration=self.registration, round=self.round, user=self.member,
            )

    def test_registration_invite_is_unique_per_request_and_email(self):
        RegistrationInvite.objects.create(request=self.request, email="invitee@example.test")
        with self.assertRaises(IntegrityError), transaction.atomic():
            RegistrationInvite.objects.create(request=self.request, email="invitee@example.test")
