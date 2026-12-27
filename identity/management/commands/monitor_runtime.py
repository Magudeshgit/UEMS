import json
import os
import shutil
from datetime import timedelta
from pathlib import Path

from celery import current_app
from django.conf import settings
from django.core.mail import mail_admins
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from identity.models import EmailLog


class Command(BaseCommand):
    help = "Check database, worker, disk, and stale mail queue without logging user data."

    def add_arguments(self, parser):
        parser.add_argument("--state-file", default=os.getenv("DJANGO_MONITOR_STATE_FILE", ""))

    def handle(self, *args, **options):
        failed = []
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:
            failed.append("database")
        try:
            inspector = current_app.control.inspect(timeout=2)
            if not inspector or not inspector.ping():
                failed.append("worker")
        except Exception:
            failed.append("worker")
        database_path = Path(settings.DATABASES["default"]["NAME"])
        minimum_free = int(os.getenv("DJANGO_MIN_FREE_BYTES", str(2 * 1024**3)))
        try:
            if shutil.disk_usage(database_path.parent).free < minimum_free:
                failed.append("disk")
        except OSError:
            failed.append("disk")
        stale_before = timezone.now() - timedelta(minutes=10)
        if EmailLog.objects.filter(
            status__in=("queued", "retrying"), notification__created_at__lt=stale_before,
        ).exists():
            failed.append("mail_queue")

        failed = sorted(set(failed))
        state_path = Path(options["state_file"] or database_path.parent / "monitor-state.json").expanduser()
        previous = []
        try:
            previous = json.loads(state_path.read_text(encoding="utf-8")).get("failed", [])
        except (OSError, ValueError, AttributeError):
            pass
        if failed != previous:
            status = "failed" if failed else "recovered"
            details = ", ".join(failed) if failed else ", ".join(previous)
            if getattr(settings, "ADMINS", []):
                mail_admins(
                    subject=f"UEMS runtime checks {status}",
                    message=f"Runtime check state: {status}. Check codes: {details or 'none'}.",
                    fail_silently=True,
                )
        state_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = state_path.with_name(f".{state_path.name}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps({"failed": failed}), encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, state_path)
        if failed:
            raise CommandError(f"Runtime checks failed: {', '.join(failed)}")
        self.stdout.write("Runtime checks passed.")
