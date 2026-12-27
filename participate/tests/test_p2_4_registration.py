import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.db import close_old_connections
from django.test import Client, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from identity.tests.factories import make_user
from participate.models import Registration, RegistrationMember
from provision.models import RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class IndividualRegistrationTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.owner = make_user("p24-owner@example.test")
        self.event = make_event(self.owner, name="P24 Event")
        self.event.status = "PUBLISHED"
        self.event.save(update_fields=["status"])
        self.round = make_round(self.event)
        self.config = RegistrationConfiguration.objects.create(
            round=self.round, registration_start=timezone.now() - timedelta(minutes=1),
            registration_end=timezone.now() + timedelta(hours=1), max_participants=1,
        )
        self.users = [make_user(f"p24-user-{i}@example.test", profile="internal") for i in range(6)]

    def test_one_seat_allows_exactly_one_concurrent_registration(self):
        from participate.services.registration import register_individual
        barrier = threading.Barrier(len(self.users))

        def attempt(user_id):
            close_old_connections()
            user = type(self.owner).objects.get(pk=user_id)
            barrier.wait()
            try:
                result = register_individual(user, self.round.pk)
                return result.allowed
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=len(self.users)) as pool:
            results = list(pool.map(attempt, [user.pk for user in self.users]))
        self.assertEqual(sum(results), 1)
        self.assertEqual(Registration.objects.filter(round=self.round).count(), 1)
        self.assertEqual(RegistrationMember.objects.filter(round=self.round).count(), 1)

    def test_post_creates_registration_and_get_does_not(self):
        user = self.users[0]
        client = Client()
        client.force_login(user)
        url = reverse("register_individual", kwargs={"round_id": self.round.pk})
        self.assertEqual(client.get(url).status_code, 405)
        response = client.post(url)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Registration.objects.filter(round=self.round, registrar=user).exists())

    def test_registration_refuses_anonymous_and_full_round(self):
        url = reverse("register_individual", kwargs={"round_id": self.round.pk})
        self.assertEqual(Client().post(url).status_code, 302)
        Registration.objects.create(round=self.round, registrar=self.users[0])
        client = Client()
        client.force_login(self.users[1])
        self.assertEqual(client.post(url).status_code, 409)
        self.assertEqual(Registration.objects.filter(round=self.round).count(), 1)
