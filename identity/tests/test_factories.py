from django.test import TestCase

from identity.tests.factories import make_user


class FactoryTests(TestCase):
    def test_builds_each_supported_profile_type(self):
        internal = make_user("internal@example.test", profile="internal")
        external = make_user("external@example.test", profile="external")
        faculty = make_user("faculty@example.test", profile="faculty")

        self.assertEqual(internal.get_user_type(), "student")
        self.assertEqual(external.get_user_type(), "external_student")
        self.assertEqual(faculty.get_user_type(), "faculty")
