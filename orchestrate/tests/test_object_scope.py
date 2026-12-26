from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import Group
from django.urls import reverse
from django.test import TestCase, Client
from django.utils import timezone

from identity.models import AccessControl
from identity.tests.factories import make_delegate, make_user
from provision.models import EventRound, EvaluationTemplate, RegistrationConfiguration
from provision.tests.factories import make_event, make_round


class ObjectScopeTests(TestCase):
    def setUp(self):
        self.owner = make_user("scope-owner@example.test")
        organizer, _ = Group.objects.get_or_create(name="organizer")
        self.owner.groups.add(organizer)
        self.event = make_event(self.owner, name="Scope Event")
        self.round = self.event.tracks.get(default_track=True).rounds.first()
        self.config = RegistrationConfiguration.objects.get(round=self.round)
        self.original_start = self.config.registration_start
        self.other_round = make_round(self.event, self.owner, name="Other Round")
        self.delegate = make_delegate("scope-delegate@example.test")
        event_type = ContentType.objects.get_for_model(self.event)
        config_type = ContentType.objects.get_for_model(RegistrationConfiguration)
        AccessControl.objects.create(
            user=self.delegate,
            event=self.event,
            content_type=event_type,
            object_id=self.event.pk,
            code_name="read_event",
        )
        AccessControl.objects.create(
            user=self.delegate,
            event=self.event,
            content_type=config_type,
            object_id=self.other_round.pk,
            code_name="update_registration_config",
        )

    def test_delegate_cannot_use_another_round_permission_for_config(self):
        client = Client(raise_request_exception=False)
        client.force_login(self.delegate)
        response = client.post(
            reverse("edit_registration_config", kwargs={
                "uuid": self.event.uuid,
                "event_name": self.event.event_name,
                "round_id": self.other_round.pk,
                "config_id": self.config.pk,
            }),
            {"registration_start": timezone.now().isoformat()},
        )

        self.assertIn(response.status_code, {403, 404})
        self.config.refresh_from_db()
        self.assertEqual(self.config.registration_start, self.original_start)

    def test_event_scoped_acl_is_not_rendered_as_foreign_round_access(self):
        foreign_owner = make_user("foreign-owner@example.test")
        foreign_event = make_event(foreign_owner, name="Foreign Event")
        foreign_round = foreign_event.tracks.get(default_track=True).rounds.get(default_round=True)
        AccessControl.objects.create(
            user=self.delegate,
            event=self.event,
            content_type=ContentType.objects.get_for_model(EvaluationTemplate),
            object_id=foreign_round.pk,
            code_name="read_evaluation_template",
        )

        client = Client()
        client.force_login(self.owner)
        response = client.get(reverse("manage_access", kwargs={
            "uuid": self.event.uuid,
            "event_name": self.event.event_name,
        }))

        self.assertEqual(response.status_code, 200)
        round_access_ids = {row["object_id"] for row in response.context["acts"]}
        self.assertNotIn(foreign_round.pk, round_access_ids)
