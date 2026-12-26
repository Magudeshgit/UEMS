"""Phase 0 acceptance tests. Owned by the project owner: agents must not edit."""
import contextlib, io, json, os, subprocess, sys
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase, Client
from django.utils import timezone

from identity.models import AccessControl, BaseConfiguration, CustomUser
from provision.models import (Event, EventTrack, RegistrationConfiguration, TeamConfiguration,
    JuryPanelConfiguration, EvaluationTemplate, FileSubmissionManager)

DENIED = {302, 403, 404, 405}
PASSWORD = "S3cret-Pass-991"


def make_user(email, *groups):
    user = CustomUser.objects.create_user(email=email, password=PASSWORD,
                                          first_name=email.split("@")[0], last_name="T")
    for name in groups:
        user.groups.add(Group.objects.get_or_create(name=name)[0])
    return user


def make_event(creator, name):
    now = timezone.now()
    return Event.objects.create(event_name=name, event_start=now + timedelta(days=5),
        event_end=now + timedelta(days=8), event_venue="Hall", event_generic="EXECUTION",
        organizer_name="Org", creator=creator)


def client_for(user=None, **kwargs):
    client = Client(raise_request_exception=False, **kwargs)
    if user:
        client.force_login(user)
    return client


class Base(TestCase):
    def setUp(self):
        BaseConfiguration.objects.get_or_create(active=True)
        for name in ("organizer", "event_creator"):
            Group.objects.get_or_create(name=name)
        self.owner = make_user("owner@mcet.in", "organizer", "event_creator")
        self.other = make_user("other@mcet.in", "organizer", "event_creator")
        self.delegate = make_user("delegate@mcet.in", "organizer")
        self.plain = make_user("plain@mcet.in")
        self.event = make_event(self.owner, "Alpha")
        self.other_event = make_event(self.other, "Beta")
        self.acl = AccessControl.objects.create(user=self.delegate, event=self.event,
            content_type=ContentType.objects.get_for_model(Event),
            object_id=self.event.id, code_name="read_access")


class P01Settings(TestCase):
    def load(self, **env):
        return subprocess.run([sys.executable, "-c",
            "import UEMS.settings as s; print(s.DEBUG)"], cwd=settings.BASE_DIR,
            env={**os.environ, **env}, capture_output=True, text=True)

    def test_debug_off_by_default(self):
        result = self.load(DJANGO_DEBUG="", DJANGO_SECRET_KEY="x" * 50)
        self.assertEqual(result.stdout.strip(), "False", result.stderr)

    def test_secret_key_required_without_debug(self):
        self.assertNotEqual(self.load(DJANGO_DEBUG="", DJANGO_SECRET_KEY="").returncode, 0)


class P03IdentityViews(Base):
    def urls(self):
        e, u = self.event.uuid, self.delegate.id
        round_id = self.event.tracks.first().rounds.first().id
        return [f"/identity/delegate-permission-scope/{e}/x/",
                f"/identity/delegate-permission/{e}/x/",
                f"/identity/manage-user-scope/{e}/x/{u}/",
                f"/identity/manage-permission/{e}/x/{round_id}/{u}/",
                f"/identity/revoke-scope/{e}/x/{u}/",
                f"/identity/revoke-permission/{e}/{round_id}/{u}/"]

    def test_outsiders_refused(self):
        for who in (None, self.plain, self.other, self.delegate):
            for url in self.urls():
                for method in ("get", "post"):
                    with self.subTest(who=str(who), url=url, method=method):
                        response = getattr(client_for(who), method)(url)
                        self.assertIn(response.status_code, DENIED)
                        self.assertTrue(AccessControl.objects.filter(id=self.acl.id).exists())

    def test_get_never_revokes(self):
        client_for(self.owner).get(self.urls()[4])
        self.assertTrue(AccessControl.objects.filter(id=self.acl.id).exists())

    def test_owner_can_revoke_by_post(self):
        client_for(self.owner).post(self.urls()[4])
        self.assertFalse(AccessControl.objects.filter(id=self.acl.id).exists())

    def test_password_never_printed(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            client_for().post("/identity/signin-submit/",
                              {"email": "plain@mcet.in", "password": PASSWORD})
        self.assertNotIn(PASSWORD, out.getvalue())


class P04Apis(Base):
    PRESIGN = "/api/provision/presigned-url/"
    AUTOFILL = "/api/provision/user-autofill/"

    def presign(self, user, name="photo.png", op="delete_object"):
        with mock.patch("provision.fileHelper.s3_client.generate_presigned_url",
                        return_value="https://signed.invalid/u") as signer:
            response = client_for(user).post(self.PRESIGN,
                {"type": op, "filenameArray": json.dumps([name])})
        return response, signer

    def autofill(self, client, query):
        return client.post(self.AUTOFILL, json.dumps({"query": query}),
                           content_type="application/json")

    def test_presign_anonymous_refused(self):
        response, signer = self.presign(None)
        self.assertIn(response.status_code, {302, 401, 403})
        signer.assert_not_called()

    def test_presign_put_only_with_server_key(self):
        response, signer = self.presign(self.owner)
        self.assertEqual(response.status_code, 200)
        item = response.json()["photo.png"]
        self.assertNotEqual(item["key"], "photo.png")
        self.assertIn("url", item)
        self.assertEqual(signer.call_args.args[0], "put_object")

    def test_presign_bad_extension(self):
        response, signer = self.presign(self.owner, name="run.exe")
        self.assertEqual(response.status_code, 400)
        signer.assert_not_called()

    def test_autofill_refused(self):
        for who in (None, self.plain):
            self.assertIn(self.autofill(client_for(who), "mcet").status_code, {302, 401, 403})

    def test_autofill_needs_three_characters(self):
        response = self.autofill(client_for(self.owner), "@")
        self.assertTrue(response.status_code == 400 or response.json() == [])

    def test_autofill_requires_csrf(self):
        client = client_for(self.owner, enforce_csrf_checks=True)
        self.assertEqual(self.autofill(client, "mcet").status_code, 403)

    def test_template_api_blocks_other_event(self):
        response = client_for(self.other).post("/api/provision/evaluation-template/create/",
            json.dumps({"template_name": "x", "event_id": self.event.id}),
            content_type="application/json")
        self.assertIn(response.status_code, {403, 404})
        self.assertFalse(EvaluationTemplate.objects.filter(event=self.event).exists())


class P05ObjectScope(Base):
    """`other` owns Beta and must not reach Alpha's objects through Beta URLs."""
    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.track = EventTrack.objects.create(event=self.event, track_name="T2", creator=self.owner)
        self.round = self.event.tracks.get(default_track=True).rounds.first()
        self.reg = RegistrationConfiguration.objects.get(round=self.round)
        self.team = TeamConfiguration.objects.create(event=self.event,
            team_configuration_name="Duo", creator=self.owner)
        self.template = EvaluationTemplate.objects.create(event=self.event,
            template_name="T", creator=self.owner)
        self.panel = JuryPanelConfiguration.objects.create(round=self.round, jury_panel_name="P",
            judging_window_start=now, judging_window_end=now + timedelta(days=1), creator=self.owner)
        self.files = FileSubmissionManager.objects.create(round=self.round,
            context="Docs", creator=self.owner)

    def assert_blocked(self, url, obj, methods=("get", "post")):
        before = type(obj).objects.filter(pk=obj.pk).values().first()
        self.assertIsNotNone(before, "already deleted by an earlier request")
        for method in methods:
            with self.subTest(url=url, method=method):
                response = getattr(client_for(self.other), method)(url)
                self.assertIn(response.status_code, {403, 404, 405})
                after = type(obj).objects.filter(pk=obj.pk).values().first()
                self.assertEqual(after, before)

    def test_module_configs(self):
        base, tail, r = "/orchestrate/", f"{self.other_event.uuid}/Beta", self.round.id
        for module, obj in (("registration-configuration", self.reg), ("jury-panel", self.panel),
                            ("file-submission", self.files)):
            for action in ("edit", "delete"):
                self.assert_blocked(f"{base}{module}/{tail}/{action}/{r}/{obj.id}/", obj)
        for module, obj in (("evaluation-templates", self.template), ("team-configuration", self.team)):
            for action in ("edit", "delete"):
                self.assert_blocked(f"{base}{module}/{tail}/{action}/{obj.id}/", obj)

    def test_tracks_and_rounds(self):
        e = self.other_event.uuid
        for action in ("edit", "delete"):
            self.assert_blocked(f"/orchestrate/{action}-track/{e}/{self.track.id}/", self.track)
            self.assert_blocked(f"/orchestrate/{action}-round/{e}/{self.round.id}/", self.round)

    def test_get_never_deletes(self):
        e = self.event.uuid
        client_for(self.owner).get(f"/orchestrate/delete-track/{e}/{self.track.id}/")
        self.assertTrue(EventTrack.objects.filter(id=self.track.id).exists())

    def test_owner_can_still_delete_own_config(self):
        client_for(self.owner).post(
            f"/orchestrate/team-configuration/{self.event.uuid}/Alpha/delete/{self.team.id}/")
        self.assertFalse(TeamConfiguration.objects.filter(id=self.team.id).exists())
