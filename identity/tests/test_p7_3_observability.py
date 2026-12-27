from unittest.mock import MagicMock, patch
import tempfile
from pathlib import Path

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from UEMS.logging import SafeAdminEmailHandler, SafeRequestFormatter


class HealthEndpointTests(SimpleTestCase):
    def test_liveness_and_readiness_are_get_only_and_do_not_expose_diagnostics(self):
        self.assertEqual(self.client.get(reverse("health_live")).json(), {"status": "ok"})
        self.assertEqual(self.client.post(reverse("health_live")).status_code, 405)
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.fetchone.return_value = (1,)
        broker = MagicMock()
        database = MagicMock()
        database.cursor.return_value = cursor
        with patch("UEMS.health.connection", database), patch(
            "UEMS.health.current_app.connection_for_write", return_value=broker,
        ):
            response = self.client.get(reverse("health_ready"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        broker.ensure_connection.assert_called_once_with(max_retries=0)
        broker.release.assert_called_once_with()

    def test_readiness_failure_returns_generic_503_and_never_exception_text(self):
        database = MagicMock()
        database.cursor.side_effect = RuntimeError("contains-private-value")
        with patch("UEMS.health.connection", database):
            response = self.client.get(reverse("health_ready"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
        self.assertNotIn("contains-private-value", response.content.decode())

    @override_settings(DEBUG=False)
    def test_custom_not_found_page_uses_the_institutional_mark(self):
        response = self.client.get("/this-path-is-not-a-uems-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
        self.assertContains(response, "images/mcetlogo.png", status_code=404)


class SafeErrorMailTests(SimpleTestCase):
    @patch("UEMS.logging.mail_admins")
    @patch("UEMS.logging.settings.ADMINS", [("Admin", "admin@example.test")], create=True)
    def test_error_email_omits_request_and_exception_contents(self, mail_admins):
        handler = SafeAdminEmailHandler()
        record = MagicMock()
        record.levelno = 40
        record.exc_info = (Exception, Exception("private-value"), None)
        handler.emit(record)
        mail_admins.assert_called_once()
        args, kwargs = mail_admins.call_args
        self.assertNotIn("private-value", str(args) + str(kwargs))
        self.assertTrue(kwargs["fail_silently"])

    def test_request_log_formatter_does_not_include_path_or_exception_data(self):
        record = MagicMock()
        record.levelname = "ERROR"
        message = SafeRequestFormatter().format(record)
        self.assertNotIn("email", message)
        self.assertNotIn("private", message)


class RuntimeMonitorTests(SimpleTestCase):
    @patch("identity.management.commands.monitor_runtime.settings.ADMINS", [("Admin", "admin@example.test")], create=True)
    @patch("identity.management.commands.monitor_runtime.mail_admins")
    @patch("identity.management.commands.monitor_runtime.EmailLog.objects.filter")
    @patch("identity.management.commands.monitor_runtime.shutil.disk_usage")
    @patch("identity.management.commands.monitor_runtime.current_app.control.inspect")
    @patch("identity.management.commands.monitor_runtime.connection")
    def test_monitor_sends_generic_transition_alert_once(self, db, inspect, disk, queue, mail_admins):
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        db.cursor.side_effect = RuntimeError("private database value")
        inspect.return_value.ping.return_value = {"uems-worker@host": {"ok": "pong"}}
        disk.return_value.free = 100 * 1024**3
        queue.return_value.exists.return_value = False
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state.json"
            for _ in range(2):
                with self.assertRaises(CommandError):
                    call_command("monitor_runtime", state_file=str(state), verbosity=0)
            self.assertEqual(state.read_text(encoding="utf-8"), '{"failed": ["database"]}')
        mail_admins.assert_called_once()
        args, kwargs = mail_admins.call_args
        self.assertNotIn("private database value", str(args) + str(kwargs))
