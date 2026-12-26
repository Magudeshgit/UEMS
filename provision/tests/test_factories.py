from django.test import TestCase

from identity.tests.factories import make_delegate
from provision.tests.factories import make_event, make_round


class ProvisionFactoryTests(TestCase):
    def test_builds_event_round_and_delegate(self):
        event = make_event(name="Factory Event")
        round_obj = make_round(event, name="Factory Round")
        delegate = make_delegate("factory-delegate@example.test", event=event)

        self.assertEqual(round_obj.track.event, event)
        self.assertTrue(delegate.groups.filter(name="organizer").exists())
        self.assertTrue(delegate.accesscontrol_set.filter(event=event).exists())
