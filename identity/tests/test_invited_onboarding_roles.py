from datetime import timedelta

from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.utils import timezone

from identity.helpers import handle_invited_user_signup
from identity.models import AccessControlMap, UserInvitation
from identity.tests.factories import make_user
from provision.models import Event, EventRound, EventTrack, JuryPanelConfiguration


class InvitedOnboardingRoleTests(TestCase):
    def setUp(self):
        Group.objects.get_or_create(name="organizer")
        self.user = make_user("invitee@example.test")
        self.owner = make_user("invite-owner@example.test")
        now = timezone.now()
        self.event = Event.objects.create(
            event_name="Invitation Event",
            event_start=now + timedelta(days=2),
            event_end=now + timedelta(days=5),
            event_venue="Test Hall",
            event_generic="CONTAINER",
            organizer_name="Test Organizer",
            creator=self.owner,
        )

    def invite(self, context_object, purpose):
        return UserInvitation.objects.create(
            email=self.user.email,
            invited_by=self.owner,
            event=self.event,
            context_model=ContentType.objects.get_for_model(context_object),
            context_object_id=context_object.pk,
            purpose=purpose,
        )

    def test_signup_without_invitation_does_not_grant_organizer(self):
        handle_invited_user_signup(self.user)

        self.assertFalse(self.user.groups.filter(name="organizer").exists())

    def test_jury_invitation_attaches_user_without_organizer_role(self):
        track = EventTrack.objects.create(
            event=self.event, track_name="Test Track", creator=self.owner
        )
        round_obj = EventRound.objects.create(
            track=track,
            round_name="Test Round",
            round_generic="PUBLIC",
            round_mode="OFFLINE",
            round_start=timezone.now(),
            round_end=timezone.now() + timedelta(days=1),
            round_venue="Test Hall",
            creator=self.owner,
        )
        panel = JuryPanelConfiguration.objects.create(
            round=round_obj,
            jury_panel_name="Test Panel",
            judging_window_start=timezone.now(),
            judging_window_end=timezone.now() + timedelta(days=1),
            creator=self.owner,
        )
        self.invite(panel, "Jury Panel Member")

        handle_invited_user_signup(self.user)

        self.assertTrue(panel.juries.filter(pk=self.user.pk).exists())
        self.assertFalse(self.user.groups.filter(name="organizer").exists())

    def test_event_organizer_invitation_grants_organizer_role(self):
        access_map = AccessControlMap.objects.create(
            name="Organizer ACLs", creator=self.owner
        )
        self.invite(access_map, "Event Organizing Member")

        handle_invited_user_signup(self.user)

        self.assertTrue(self.user.groups.filter(name="organizer").exists())
