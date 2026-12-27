import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.db import connection
from django.test import TransactionTestCase

from identity.tests.factories import make_user


class SQLiteBackupCommandTests(TransactionTestCase):
    def test_backup_is_integrity_checked_and_restorable(self):
        user = make_user("phase7-restore@example.test")
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "uems-backup.sqlite3"
            call_command("backup_sqlite", destination=str(backup_path), verbosity=0)
            self.assertTrue(backup_path.is_file())
            with closing(sqlite3.connect(backup_path)) as restored:
                self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertIsNotNone(restored.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='django_migrations'",
                ).fetchone())
                self.assertEqual(restored.execute(
                    "SELECT email FROM identity_customuser WHERE id=?", (user.pk,),
                ).fetchone()[0], user.email)

    def test_backup_rejects_same_file_and_offsite_copy_uses_explicit_remote(self):
        database_path = Path(connection.settings_dict["NAME"])
        with self.assertRaises(CommandError):
            call_command("backup_sqlite", destination=str(database_path), verbosity=0)
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "uems-backup.sqlite3"
            with patch("identity.management.commands.backup_sqlite.subprocess.run") as run:
                call_command(
                    "backup_sqlite", destination=str(backup_path), offsite="archive:uems/nightly.sqlite3", verbosity=0,
                )
            run.assert_called_once_with(
                ["rclone", "copyto", str(backup_path), "archive:uems/nightly.sqlite3"],
                check=True, capture_output=True, text=True, timeout=120,
            )
