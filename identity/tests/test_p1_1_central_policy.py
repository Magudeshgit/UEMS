from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from identity.models import AccessControl
from identity.policy import can
from identity.tests.factories import make_user
from provision.models import Event
from provision.tests.factories import make_event, make_round


class CentralPolicyMatrixTests(TestCase):
    def setUp(self):
        self.creator = make_user("policy-owner@example.test")
        self.delegate = make_user("policy-delegate@example.test")
        self.stranger = make_user("policy-stranger@example.test")
        self.event = make_event(self.creator, name="Policy Event")
        self.other_event = make_event(self.stranger, name="Other Policy Event")
        self.round_a = make_round(self.event, name="Round A")
        self.round_b = make_round(self.event, name="Round B")
        self.round_type = ContentType.objects.get_for_model(self.round_a)
        self.event_type = ContentType.objects.get_for_model(Event)

    def grant(self, code, *, obj=None, event=None):
        event = event or self.event
        if obj is None:
            obj = event
        content_object = obj
        object_id = obj.pk
        if code.endswith("registration_config") and obj == self.round_a:
            from provision.models import RegistrationConfiguration
            content_object = RegistrationConfiguration
        AccessControl.objects.create(
            user=self.delegate, event=event,
            content_type=ContentType.objects.get_for_model(content_object),
            object_id=object_id, code_name=code,
        )

    def test_creator_has_every_catalogued_code_on_own_event(self):
        from identity.policy import PERMISSION_CODES
        for code in PERMISSION_CODES:
            with self.subTest(code=code):
                self.assertTrue(can(self.creator, code, self.event, self.round_a))

    def test_delegate_receives_only_exact_granted_code(self):
        self.grant("update_registration_config", obj=self.round_a)
        self.assertTrue(can(self.delegate, "update_registration_config", self.event, self.round_a))
        self.assertFalse(can(self.delegate, "read_registration_config", self.event, self.round_a))
        self.assertFalse(can(self.delegate, "create_registration_config", self.event, self.round_a))

    def test_round_grant_never_applies_to_another_round(self):
        self.grant("update_registration_config", obj=self.round_a)
        self.assertFalse(can(self.delegate, "update_registration_config", self.event, self.round_b))

    def test_stranger_and_anonymous_have_no_organizer_access(self):
        self.grant("read_event", obj=self.event)
        self.assertFalse(can(self.stranger, "read_event", self.event))
        self.assertFalse(can(type("Anonymous", (), {"is_authenticated": False})(), "read_event", self.event))

    def test_grant_on_another_event_does_not_apply(self):
        self.grant("update_event_config", obj=self.other_event, event=self.other_event)
        self.assertFalse(can(self.delegate, "update_event_config", self.event))
