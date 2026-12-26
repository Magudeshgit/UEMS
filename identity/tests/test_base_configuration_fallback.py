from django.test import TestCase
from django.urls import reverse

from identity.models import BaseConfiguration


class BaseConfigurationFallbackTests(TestCase):
    def test_signup_and_signin_redirect_to_auth_closed_when_setup_is_missing(self):
        BaseConfiguration.objects.all().delete()
        for name in ("signup", "signin"):
            with self.subTest(route=name):
                response = self.client.get(reverse(name))
                self.assertRedirects(response, reverse("auth_closed"), fetch_redirect_response=False)

    def test_signup_and_signin_work_when_active_configuration_exists(self):
        BaseConfiguration.objects.create(active=True, configuration_name="Test auth config")
        self.assertEqual(self.client.get(reverse("signup")).status_code, 200)
        self.assertEqual(self.client.get(reverse("signin")).status_code, 200)
