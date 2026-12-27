import threading

from django.test import SimpleTestCase, override_settings
from unittest.mock import patch

from UEMS import startup_diagnostics


class StartupDiagnosticsTests(SimpleTestCase):
    @override_settings(DEBUG=False)
    def test_dependency_checks_start_concurrently_without_blocking_startup(self):
        release_checks = threading.Event()
        started = {name: threading.Event() for name in ("r2", "smtp", "celery")}
        finished = {name: threading.Event() for name in started}

        def blocked_check(name):
            started[name].set()
            release_checks.wait(timeout=2)
            finished[name].set()

        with (
            patch.object(startup_diagnostics, "_checked", False),
            patch.object(startup_diagnostics, "_check_r2", side_effect=lambda: blocked_check("r2")),
            patch.object(startup_diagnostics, "_check_smtp", side_effect=lambda: blocked_check("smtp")),
            patch.object(startup_diagnostics, "_check_celery", side_effect=lambda: blocked_check("celery")),
        ):
            caller = threading.Thread(target=startup_diagnostics.log_dependency_status)
            caller.start()
            try:
                caller.join(timeout=0.5)
                self.assertFalse(caller.is_alive(), "startup waited for dependency checks")
                self.assertTrue(all(check_started.wait(timeout=0.5) for check_started in started.values()))
            finally:
                release_checks.set()
                caller.join(timeout=1)

            self.assertTrue(all(check_finished.wait(timeout=1) for check_finished in finished.values()))
