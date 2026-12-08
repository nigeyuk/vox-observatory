from contextlib import closing
import fcntl
from pathlib import Path
import sqlite3
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import patch

from database import backup, engine
from test_database import LEGACY_SYSTEM, sample


class BackupTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = directory / "live" / "fixture.sqlite3"
        self.target = directory / "recovery" / "fixture.db"
        engine.initialise(self.source)
        self.add_sample(second=1)

    def add_sample(self, *, second):
        row = sample(engine.SYSTEM_FIELDS, timestamp=f"2026-01-01T00:00:{second:02}+00:00")
        engine.store_sample("system_metrics", row, path=self.source)

    def test_wal_backup_preserves_committed_history_during_write(self):
        ready, release = Event(), Event()
        errors = []

        def writer():
            try:
                with closing(engine.connect(self.source)) as connection, connection:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute("UPDATE system_metrics SET cpu_percent=40")
                    ready.set()
                    if not release.wait(10):
                        raise RuntimeError("Test backup did not complete while the writer was active.")
            except Exception as error:
                errors.append(error)
                ready.set()

        thread = Thread(target=writer)
        with closing(engine.connect(self.source)) as keep_wal_open:
            keep_wal_open.execute("SELECT COUNT(*) FROM system_metrics").fetchone()
            self.add_sample(second=2)
            self.assertGreater(self.source.with_name(self.source.name + "-wal").stat().st_size, 0)
            thread.start()
            try:
                self.assertTrue(ready.wait(5))
                self.assertEqual(backup.backup_database(self.source, self.target), {
                    "system_metrics": 2, "repository_metrics": 0,
                })
            finally:
                release.set()
                thread.join(10)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(keep_wal_open.execute("SELECT cpu_percent FROM system_metrics").fetchone()[0], 40)
        with closing(sqlite3.connect(self.target)) as recovered:
            self.assertEqual(recovered.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(recovered.execute("PRAGMA journal_mode").fetchone(), ("delete",))
            self.assertEqual(recovered.execute(
                "SELECT id, cpu_percent FROM system_metrics ORDER BY id"
            ).fetchall(), [(1, 1.0), (2, 1.0)])
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)

    def test_failed_publication_keeps_previous_copy_and_cleans_staging(self):
        backup.backup_database(self.source, self.target)
        previous = self.target.read_bytes()
        self.add_sample(second=2)
        with patch("runtime_files.os.replace", side_effect=OSError("synthetic failure")):
            with self.assertRaisesRegex(OSError, "synthetic failure"):
                backup.backup_database(self.source, self.target)
        self.assertEqual(self.target.read_bytes(), previous)
        self.assertFalse(list(self.target.parent.glob("*.tmp*")))
        self.assertEqual(backup.backup_database(self.source, self.target)["system_metrics"], 2)

    def test_validation_failure_leaves_previous_copy(self):
        backup.backup_database(self.source, self.target)
        previous = self.target.read_bytes()
        invalid = self.source.with_name("invalid.sqlite3")
        with closing(engine.connect(invalid, create=True)) as connection, connection:
            connection.execute("CREATE TABLE unrelated (id INTEGER)")
        with self.assertRaisesRegex(backup.BackupError, "supported Observatory schema"):
            backup.backup_database(invalid, self.target)
        self.assertEqual(self.target.read_bytes(), previous)
        self.assertFalse(list(self.target.parent.glob("*.tmp*")))

    def test_publisher_lock_prevents_replacement(self):
        backup.backup_database(self.source, self.target)
        previous = self.target.read_bytes()
        lock = self.target.with_name(self.target.name + ".lock")
        with lock.open("rb") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(backup.BackupBusy):
                backup.backup_database(self.source, self.target)
        self.assertEqual(self.target.read_bytes(), previous)

    def test_partial_baseline_can_be_backed_up_before_migration(self):
        baseline = self.source.with_name("legacy.sqlite3")
        with closing(engine.connect(baseline, create=True)) as connection, connection:
            connection.execute(LEGACY_SYSTEM)
        counts = backup.backup_database(baseline, self.target)
        self.assertEqual(counts, {"system_metrics": 0, "repository_metrics": None})
        with closing(engine.connect(baseline, read_only=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)

    def test_refuses_source_and_sidecar_destinations(self):
        for path in (self.source, self.source.with_name(self.source.name + "-wal")):
            with self.subTest(path=path.name), self.assertRaises(backup.BackupError):
                backup.backup_database(self.source, path)
