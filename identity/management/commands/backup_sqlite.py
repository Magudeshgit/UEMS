import os
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create an integrity-checked SQLite backup and optionally copy it offsite with rclone."

    def add_arguments(self, parser):
        parser.add_argument("--destination", help="Exact local backup filename.")
        parser.add_argument("--backup-dir", help="Local backup directory when no exact filename is given.")
        parser.add_argument("--offsite", help="Configured rclone destination for this backup file.")
        parser.add_argument("--keep-days", type=int, default=30)

    def handle(self, *args, **options):
        source = Path(settings.DATABASES["default"]["NAME"]).resolve()
        if not source.is_file():
            raise CommandError("The configured SQLite database file does not exist.")
        destination_value = options["destination"]
        backup_dir = options["backup_dir"] or os.getenv("DJANGO_BACKUP_DIR", "")
        if destination_value:
            destination = Path(destination_value).expanduser().resolve()
        elif backup_dir:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            destination = Path(backup_dir).expanduser().resolve() / f"uems-{timestamp}.sqlite3"
        else:
            raise CommandError("Provide --destination or configure DJANGO_BACKUP_DIR.")
        if source == destination:
            raise CommandError("Backup destination must be different from the live database.")
        if options["keep_days"] < 1:
            raise CommandError("keep-days must be at least one.")

        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
        try:
            with closing(sqlite3.connect(source, timeout=30)) as source_db:
                with closing(sqlite3.connect(temporary, timeout=30)) as backup_db:
                    source_db.backup(backup_db)
                    result = backup_db.execute("PRAGMA integrity_check").fetchone()
                    if not result or result[0] != "ok":
                        raise CommandError("SQLite backup integrity check failed.")
            os.chmod(temporary, 0o600)
            os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink()

        remote = options["offsite"] or os.getenv("DJANGO_BACKUP_REMOTE", "").strip()
        if remote:
            try:
                subprocess.run(
                    ["rclone", "copyto", str(destination), remote],
                    check=True, capture_output=True, text=True, timeout=120,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise CommandError("Local backup succeeded but offsite copy failed.") from exc

        cutoff = datetime.now(timezone.utc).timestamp() - timedelta(days=options["keep_days"]).total_seconds()
        for candidate in destination.parent.glob("uems-*.sqlite3"):
            if candidate != destination and candidate.stat().st_mtime < cutoff:
                candidate.unlink()
        self.stdout.write(self.style.SUCCESS(f"SQLite backup created and checked: {destination.name}"))
