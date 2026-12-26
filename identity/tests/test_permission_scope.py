from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from identity.models import AccessControl
from identity.permissionservice import PermissionService
from identity.tests.factories import make_user
from provision.models import Event
from provision.tests.factories import make_event


class EventScopedPermissionTests(TestCase):
    def setUp(self):
        Group.objects.get_or_create(name="organizer")
        self.owner_a = make_user("scope-a-owner@example.test")
        self.owner_b = make_user("scope-b-owner@example.test")
        self.delegate = make_user("scope-a-delegate@example.test")
        self.event_a = make_event(self.owner_a, name="Scope A")
        self.event_b = make_event(self.owner_b, name="Scope B")
        self.acl = AccessControl.objects.create(
            user=self.delegate,
            event=self.event_a,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=self.event_a.pk,
            code_name="read_event",
        )

    def test_scope_form_rejects_another_events_id_without_replacing_existing_access(self):
        client = Client()
        client.force_login(self.owner_a)
        response = client.post(
            reverse("manage_user_scope", kwargs={
                "uuid": self.event_a.uuid,
                "event_name": self.event_a.event_name,
                "user_id": self.delegate.pk,
            }),
            {f"perm_read_event_config_{self.event_b.pk}": "event"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertTrue(AccessControl.objects.filter(pk=self.acl.pk).exists())
        self.assertFalse(AccessControl.objects.filter(
            user=self.delegate, event=self.event_a, object_id=self.event_b.pk
        ).exists())

    def test_new_delegate_scope_rejects_another_events_id(self):
        client = Client()
        client.force_login(self.owner_a)
        response = client.post(
            reverse("delegate_permission_scope", kwargs={
                "uuid": self.event_a.uuid,
                "event_name": self.event_a.event_name,
            }),
            {"user_email": "new-scope-delegate@example.test",
             f"perm_read_event_config_{self.event_b.pk}": "event"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(AccessControl.objects.filter(
            event=self.event_a, object_id=self.event_b.pk
        ).exists())

    def test_event_access_checks_match_both_event_and_object_id(self):
        AccessControl.objects.create(
            user=self.delegate,
            event=self.event_a,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=self.event_b.pk,
            code_name="update_event_config",
        )

        policy = PermissionService(self.delegate)
        self.assertFalse(policy.has_event_access(self.event_b.pk))
        self.assertFalse(policy.can_update_event(self.event_b.pk))
        self.assertFalse(policy.can_create_track(self.event_b.pk))

    def test_creator_can_delegate_edit_and_revoke_event_scope(self):
        new_delegate = make_user("new-scope-delegate@example.test")
        client = Client()
        client.force_login(self.owner_a)
        response = client.post(
            reverse("delegate_permission_scope", kwargs={
                "uuid": self.event_a.uuid,
                "event_name": self.event_a.event_name,
            }),
            {
                "user_email": new_delegate.email,
                f"perm_read_event_config_{self.event_a.pk}": "event",
                f"perm_update_event_config_{self.event_a.pk}": "event",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            AccessControl.objects.filter(user=new_delegate, event=self.event_a).count(), 2
        )

        response = client.post(
            reverse("manage_user_scope", kwargs={
                "uuid": self.event_a.uuid,
                "event_name": self.event_a.event_name,
                "user_id": new_delegate.pk,
            }),
            {f"perm_read_event_config_{self.event_a.pk}": "event"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            AccessControl.objects.filter(user=new_delegate, event=self.event_a).count(), 1
        )

        response = client.post(
            reverse("revoke_scope", kwargs={
                "uuid": self.event_a.uuid,
                "event_name": self.event_a.event_name,
                "user_id": new_delegate.pk,
            })
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(AccessControl.objects.filter(user=new_delegate, event=self.event_a).exists())

    def test_permission_screen_rejects_unknown_codes(self):
        client = Client()
        client.force_login(self.owner_a)
        response = client.post(
            reverse("delegate_permission", kwargs={
                "uuid": self.event_a.uuid,
                "event_name": self.event_a.event_name,
            }),
            {"existing_user_id": self.delegate.pk,
             "perm_update_everything": "event", "round_access": str(self.event_a.tracks.first().rounds.first().pk)},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AccessControl.objects.filter(user=self.delegate, code_name="update_everything").exists())
