import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.test import SimpleTestCase


class ProductionSettingsTests(SimpleTestCase):
    def _run_check(self, **environment):
        child_env = os.environ.copy()
        child_env.update({
            "DJANGO_SETTINGS_MODULE": "UEMS.production",
            "DJANGO_DEBUG": "false",
            "DJANGO_SECRET_KEY": "phase-seven-test-secret-that-is-not-used-outside-tests",
            "DJANGO_ALLOWED_HOSTS": "uems.example.test",
            "DJANGO_CSRF_TRUSTED_ORIGINS": "https://uems.example.test",
            "DJANGO_BASE_URL": "https://uems.example.test",
            "DJANGO_DATABASE_PATH": str(Path(tempfile.gettempdir()) / "uems-phase7-test.sqlite3"),
            "DJANGO_MEDIA_ROOT": str(Path(tempfile.gettempdir()) / "uems-phase7-media"),
            "CELERY_TASK_RATE_LIMIT": "30/m",
            "DJANGO_ADMINS": "Test Admin|test-admin@example.test",
            "EMAIL_HOST": "smtp.example.test",
            "EMAIL_HOST_USER": "uems@example.test",
            "SMTP_PASS": "fake-test-mail-password",
            "DEFAULT_FROM_EMAIL": "UEMS <uems@example.test>",
            "ENDPOINT_URL": "https://r2.example.test",
            "R2_ACCESS_KEY_ID": "fake-test-access-key",
            "R2_SECRET_KEY": "fake-test-secret-key",
            **environment,
        })
        return subprocess.run(
            [sys.executable, "manage.py", "check", "--deploy"],
            cwd=Path(__file__).resolve().parents[2], env=child_env,
            capture_output=True, text=True, timeout=60,
        )

    def test_production_environment_passes_deploy_checks(self):
        result = self._run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("System check identified no issues", result.stdout)
        self.assertNotIn("WARNING", result.stdout)

    def test_production_database_must_be_an_absolute_path_outside_code(self):
        inside_code = Path(__file__).resolve().parents[2] / "db.sqlite3"
        result = self._run_check(DJANGO_DATABASE_PATH=str(inside_code))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside the application code directory", result.stderr)

    def test_production_settings_refuse_missing_secret_or_database_path(self):
        for key in ("DJANGO_SECRET_KEY", "DJANGO_DATABASE_PATH", "CELERY_TASK_RATE_LIMIT"):
            environment = {
                "DJANGO_SECRET_KEY": "phase-seven-test-secret-that-is-not-used-outside-tests",
                "DJANGO_DATABASE_PATH": str(Path(tempfile.gettempdir()) / "uems-phase7-test.sqlite3"),
                "CELERY_TASK_RATE_LIMIT": "30/m",
            }
            environment[key] = ""
            result = self._run_check(**environment)
            self.assertNotEqual(result.returncode, 0, key)
            self.assertIn("must be set", result.stderr, key)
