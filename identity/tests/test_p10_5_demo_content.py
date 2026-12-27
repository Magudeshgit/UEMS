from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from identity.models import CustomUser
from provision.models import Event


@override_settings(DEBUG=True)
class PhaseTenDemoContentTests(TestCase):
    def test_demo_seed_creates_varied_published_events_for_local_artwork(self):
        call_command("seed_demo_users", stdout=StringIO())
        creator = CustomUser.objects.get(email="creator.demo@uems.local")
        events = Event.objects.filter(creator=creator, status="PUBLISHED")
        names = set(events.values_list("event_name", flat=True))
        self.assertTrue({
            "Demo Authorization Event", "Demo Robotics Challenge", "Demo Arts Week",
            "Demo Startup Studio", "Demo Community Forum",
        }.issubset(names))
        self.assertGreaterEqual(events.values_list("event_tags", flat=True).distinct().count(), 4)
