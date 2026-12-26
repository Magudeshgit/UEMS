from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from identity.models import AccessControl
from identity.policy import can
from identity.permissionservice import PermissionService
from provision.models import JuryPanelConfiguration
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

    def test_delegate_matrix_accepts_each_catalogued_code_at_its_declared_scope(self):
        from identity.policy import PERMISSION_CODES
        module_models = {
            "registration_config": ("RegistrationConfiguration", "round"),
            "jury_panel": ("JuryPanelConfiguration", "round"),
            "file_submission": ("FileSubmissionManager", "round"),
            "support_file_config": ("SupportFileEventConfiguration", "round"),
            "attendance_configuration": ("AttendanceConfiguration", "round"),
            "team_configuration": ("TeamConfiguration", "event"),
            "cohort_config": ("Cohort", "event"),
        }
        from django.apps import apps
        for code in sorted(PERMISSION_CODES):
            if code.endswith("_report"):
                typed, obj = self.round_a, self.round_a
            else:
                suffix = next((suffix for suffix in module_models if code.endswith(suffix)), None)
                if suffix:
                    model_name, scope = module_models[suffix]
                    typed = apps.get_model("provision", model_name)
                    obj = self.round_a if scope == "round" else self.event
                elif code.endswith("event_config") or code == "read_event":
                    typed, obj = self.event, self.event
                elif "track" in code and code != "create_tracks":
                    typed, obj = self.event.tracks.first(), self.event.tracks.first()
                elif "round" in code and code != "create_rounds":
                    typed, obj = self.round_a, self.round_a
                elif code == "create_rounds":
                    typed, obj = self.event.tracks.first(), self.event.tracks.first()
                else:
                    typed, obj = self.event, self.event
            access_object_id = obj.pk
            AccessControl.objects.create(
                user=self.delegate, event=self.event,
                content_type=ContentType.objects.get_for_model(typed),
                object_id=access_object_id, code_name=code,
            )
            self.assertTrue(can(self.delegate, code, self.event, obj), msg=code)
            AccessControl.objects.filter(user=self.delegate, event=self.event, code_name=code).delete()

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

    def test_jury_panel_code_grants_event_evaluation_template_access_from_its_round(self):
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(JuryPanelConfiguration),
            object_id=self.round_a.pk, code_name="read_jury_panel",
        )
        policy = PermissionService(self.delegate)
        self.assertTrue(policy.can_read_es_module("jurypanelconfiguration", str(self.event.uuid)))
        self.assertTrue(can(self.delegate, "read_jury_panel", self.event, self.round_a))
        self.assertFalse(can(self.delegate, "read_jury_panel", self.event, self.round_b))

    def test_event_module_grant_uses_exact_code_and_event_content_type(self):
        from provision.models import TeamConfiguration
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(TeamConfiguration),
            object_id=self.event.pk, code_name="update_team_configuration",
        )
        policy = PermissionService(self.delegate)
        self.assertTrue(policy.can_update_es_module("teamconfiguration", str(self.event.uuid)))
        self.assertFalse(policy.can_delete_es_module("teamconfiguration", str(self.event.uuid)))

    def test_creator_cannot_use_central_policy_for_a_foreign_round(self):
        foreign_round = make_round(self.other_event, name="Foreign Round")
        self.assertFalse(can(self.creator, "read_round_config", self.event, foreign_round))

    def test_manage_permission_stores_event_module_acl_at_event_scope(self):
        from django.test import Client
        from django.urls import reverse
        from provision.models import TeamConfiguration
        client = Client()
        client.force_login(self.creator)
        response = client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round_a.pk, "user_id": self.delegate.pk,
        }), {"perm_update_team_configuration": "teamconfiguration"})
        self.assertEqual(response.status_code, 302)
        acl = AccessControl.objects.get(user=self.delegate, code_name="update_team_configuration")
        self.assertEqual(acl.content_type, ContentType.objects.get_for_model(TeamConfiguration))
        self.assertEqual(acl.object_id, self.event.pk)
        self.assertTrue(PermissionService(self.delegate).can_update_es_module("teamconfiguration", str(self.event.uuid)))

    def test_create_action_round_filter_does_not_include_read_only_round(self):
        from provision.models import FileSubmissionManager
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=self.event.pk, code_name="read_event_config",
        )
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(FileSubmissionManager),
            object_id=self.round_a.pk, code_name="create_file_submission",
        )
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(FileSubmissionManager),
            object_id=self.round_b.pk, code_name="read_file_submission",
        )
        policy = PermissionService(self.delegate)
        self.assertEqual(list(policy.create_eligible_rounds_per_module("filesubmissionmanager", str(self.event.uuid))), [self.round_a.pk])
        self.assertEqual(list(policy.eligible_round_per_module("filesubmissionmanager", str(self.event.uuid))), [self.round_b.pk])

    def test_manage_and_revoke_round_do_not_collide_with_event_or_track_pk(self):
        from django.test import Client
        from django.urls import reverse
        from provision.models import EventTrack, RegistrationConfiguration
        event_id = self.event.pk
        track_id = self.event.tracks.first().pk
        round_id = self.round_a.pk
        # Force a colliding PK if needed by creating a grant sharing round_id on Event and EventTrack.
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=round_id, code_name="update_event_config",
        )
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventTrack),
            object_id=round_id, code_name="update_track_config",
        )
        client = Client()
        client.force_login(self.creator)
        response = client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": round_id, "user_id": self.delegate.pk,
        }), {"perm_read_registration_config": "registrationconfiguration"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=round_id, code_name="update_event_config",
        ).exists())
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventTrack),
            object_id=round_id, code_name="update_track_config",
        ).exists())
        # Resaving revokes unchecked read_* and never duplicates checked read_*.
        client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": round_id, "user_id": self.delegate.pk,
        }), {"perm_read_registration_config": "registrationconfiguration"})
        self.assertEqual(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(RegistrationConfiguration),
            object_id=round_id, code_name="read_registration_config",
        ).count(), 1)
        client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": round_id, "user_id": self.delegate.pk,
        }), {})
        self.assertFalse(AccessControl.objects.filter(
            user=self.delegate, event=self.event, code_name="read_registration_config",
        ).exists())
        # Revoke round leaves Event and EventTrack grants intact.
        client.post(reverse("revoke_permission", kwargs={
            "uuid": self.event.uuid, "round_id": round_id, "user_id": self.delegate.pk,
        }))
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=round_id, code_name="update_event_config",
        ).exists())
        self.assertEqual(event_id, self.event.pk)
        self.assertEqual(track_id, self.event.tracks.first().pk)

    def test_permission_views_reject_mismatched_code_and_model(self):
        from django.test import Client
        from django.urls import reverse
        client = Client()
        client.force_login(self.creator)
        response = client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round_a.pk, "user_id": self.delegate.pk,
        }), {"perm_update_registration_config": "event"})
        self.assertEqual(response.status_code, 400)
        response = client.post(reverse("delegate_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {
            "existing_user_id": self.delegate.pk,
            "round_access": [self.round_a.pk],
            "perm_update_registration_config": "event",
        })
        self.assertEqual(response.status_code, 400)

    def test_delegate_permission_accepts_supportfileeventconfiguration_and_dedupes_event_modules(self):
        from django.test import Client
        from django.urls import reverse
        from provision.models import SupportFileEventConfiguration, TeamConfiguration
        client = Client()
        client.force_login(self.creator)
        response = client.post(reverse("delegate_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {
            "existing_user_id": self.delegate.pk,
            "round_access": [self.round_a.pk, self.round_b.pk],
            "perm_create_support_file_config": "supportfileeventconfiguration",
            "perm_update_team_configuration": "teamconfiguration",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(TeamConfiguration),
            code_name="update_team_configuration",
        ).count(), 1)
        self.assertEqual(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(SupportFileEventConfiguration),
            code_name="create_support_file_config",
        ).count(), 2)

    def test_can_supports_team_config_and_cohort_instances_and_can_read_module_fails_closed(self):
        from provision.models import Cohort, TeamConfiguration
        team = TeamConfiguration.objects.create(event=self.event, team_configuration_name="T", creator=self.creator)
        cohort = Cohort.objects.create(cohort_name="C", creator=self.creator)
        self.assertTrue(can(self.creator, "update_team_configuration", self.event, team))
        self.assertTrue(can(self.creator, "update_cohort_config", self.event, cohort))
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(TeamConfiguration),
            object_id=self.event.pk, code_name="update_team_configuration",
        )
        self.assertTrue(can(self.delegate, "update_team_configuration", self.event, team))
        self.assertFalse(can(self.delegate, "delete_team_configuration", self.event, team))
        # can_read_module with event_id=None must fail closed.
        self.assertFalse(PermissionService(self.delegate).can_read_module("teamconfiguration"))
        self.assertFalse(PermissionService(self.delegate).can_read_module("teamconfiguration", self.other_event.pk))
        self.assertTrue(PermissionService(self.creator).can_read_module("teamconfiguration", self.event.pk))
        self.assertTrue(PermissionService(self.creator).can_read_es_module("jurypanelconfiguration", str(self.event.uuid)))
        # Even with 0 rounds, creator has jury panel template read access.
        empty_event = make_event(self.creator, name="Empty Jury Event")
        empty_event.tracks.all().delete()
        self.assertTrue(PermissionService(self.creator).can_read_es_module("jurypanelconfiguration", str(empty_event.uuid)))

    def test_delegate_permission_accepts_file_submission_and_attendance_and_manage_preserves_round_scope(self):
        from django.test import Client
        from django.urls import reverse
        from provision.models import AttendanceConfiguration, EventRound, FileSubmissionManager
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="read_round_config",
        )
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="update_round_config",
        )
        client = Client()
        client.force_login(self.creator)
        resp = client.post(reverse("delegate_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {
            "existing_user_id": self.delegate.pk,
            "round_access": [self.round_a.pk],
            "perm_create_file_submission": "filesubmissionmanager",
            "perm_read_attendance_configuration": "attendanceconfiguration",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(FileSubmissionManager),
            object_id=self.round_a.pk, code_name="create_file_submission",
        ).exists())
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(AttendanceConfiguration),
            object_id=self.round_a.pk, code_name="read_attendance_configuration",
        ).exists())
        # manage_permission must preserve eventround core scope ACLs.
        resp = client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round_a.pk, "user_id": self.delegate.pk,
        }), {"perm_read_file_submission": "filesubmissionmanager"})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="read_round_config",
        ).exists())
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="update_round_config",
        ).exists())
        # has_event_access returns 404 (not 500) on unknown event UUID.
        import uuid as uuid_mod
        self.assertEqual(client.get(reverse("event_dashboard", kwargs={
            "uuid": uuid_mod.uuid4(), "event_name": "Missing",
        })).status_code, 404)

    def test_delegate_permission_accepts_file_submission_and_attendance_models(self):
        from django.test import Client
        from django.urls import reverse
        from provision.models import AttendanceConfiguration, FileSubmissionManager
        client = Client()
        client.force_login(self.creator)
        response = client.post(reverse("delegate_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {
            "existing_user_id": self.delegate.pk,
            "round_access": [self.round_a.pk],
            "perm_create_file_submission": "filesubmissionmanager",
            "perm_read_file_submission": "filesubmissionmanager",
            "perm_create_attendance_configuration": "attendanceconfiguration",
            "perm_read_attendance_configuration": "attendanceconfiguration",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(FileSubmissionManager),
            object_id=self.round_a.pk, code_name="create_file_submission",
        ).exists())
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(AttendanceConfiguration),
            object_id=self.round_a.pk, code_name="read_attendance_configuration",
        ).exists())

    def test_manage_permission_preserves_eventround_core_scope_grants(self):
        from django.test import Client
        from django.urls import reverse
        round_ct = ContentType.objects.get_for_model(self.round_a)
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=round_ct, object_id=self.round_a.pk, code_name="read_round_config",
        )
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=round_ct, object_id=self.round_a.pk, code_name="update_round_config",
        )
        client = Client()
        client.force_login(self.creator)
        response = client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round_a.pk, "user_id": self.delegate.pk,
        }), {"perm_read_registration_config": "registrationconfiguration"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=round_ct, object_id=self.round_a.pk, code_name="read_round_config",
        ).exists())
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=round_ct, object_id=self.round_a.pk, code_name="update_round_config",
        ).exists())

    def test_has_event_access_returns_404_for_unknown_uuid(self):
        import uuid
        from django.test import Client
        from django.urls import reverse
        client = Client()
        client.force_login(self.creator)
        response = client.get(reverse("event_dashboard", kwargs={
            "uuid": uuid.uuid4(), "event_name": "missing",
        }))
        self.assertEqual(response.status_code, 404)

    def test_delegate_permission_file_and_attendance_match_template_and_manage_preserves_round_scope(self):
        from django.test import Client
        from django.urls import reverse
        from provision.models import AttendanceConfiguration, EventRound, FileSubmissionManager
        client = Client()
        client.force_login(self.creator)
        # First grant core round scope permissions.
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="read_round_config",
        )
        AccessControl.objects.create(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="update_round_config",
        )
        # Delegate File Submission and Attendance using the exact values in delegate_permissions.html.
        response = client.post(reverse("delegate_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
        }), {
            "existing_user_id": self.delegate.pk,
            "round_access": [self.round_a.pk],
            "perm_create_file_submission": "filesubmissionmanager",
            "perm_create_attendance_configuration": "attendanceconfiguration",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(FileSubmissionManager),
            object_id=self.round_a.pk, code_name="create_file_submission",
        ).exists())
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(AttendanceConfiguration),
            object_id=self.round_a.pk, code_name="create_attendance_configuration",
        ).exists())
        # Modifying module permissions via manage_permission must preserve eventround core scope rows.
        response = client.post(reverse("manage_permission", kwargs={
            "uuid": self.event.uuid, "event_name": self.event.event_name,
            "round_id": self.round_a.pk, "user_id": self.delegate.pk,
        }), {"perm_read_file_submission": "filesubmissionmanager"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="read_round_config",
        ).exists())
        self.assertTrue(AccessControl.objects.filter(
            user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(EventRound),
            object_id=self.round_a.pk, code_name="update_round_config",
        ).exists())
