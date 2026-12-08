from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from database import engine


LEGACY_SYSTEM = """
    CREATE TABLE system_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL, hostname TEXT NOT NULL,
        cpu_percent REAL NOT NULL, cpu_cores INTEGER NOT NULL,
        load_1 REAL NOT NULL, load_5 REAL NOT NULL, load_15 REAL NOT NULL,
        memory_total INTEGER NOT NULL, memory_used INTEGER NOT NULL, memory_percent REAL NOT NULL,
        swap_total INTEGER NOT NULL, swap_used INTEGER NOT NULL, disk_total INTEGER NOT NULL,
        disk_used INTEGER NOT NULL, disk_percent REAL NOT NULL, network_sent INTEGER NOT NULL,
        network_received INTEGER NOT NULL, uptime_seconds INTEGER NOT NULL, boot_time INTEGER NOT NULL
    )
"""
LEGACY_REPOSITORY = """
    CREATE TABLE repository_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL, hostname TEXT NOT NULL,
        logical_bytes INTEGER NOT NULL, stored_bytes INTEGER NOT NULL, uncompressed_bytes INTEGER NOT NULL,
        compression_ratio REAL, compression_saving REAL, overall_saving REAL, reduction_factor REAL,
        blob_count INTEGER NOT NULL, file_count INTEGER NOT NULL, snapshot_count INTEGER NOT NULL,
        development_count INTEGER NOT NULL, configuration_count INTEGER NOT NULL, other_count INTEGER NOT NULL,
        latest_development_time TEXT, latest_development_id TEXT,
        latest_configuration_time TEXT, latest_configuration_id TEXT, collection_seconds REAL NOT NULL
    )
"""


def sample(fields, **overrides):
    row = {field: 1 for field, definition in fields.items() if "NOT NULL" in definition}
    row.update(timestamp="2026-01-01T00:00:00+00:00", hostname="fixture")
    row.update(overrides)
    return row


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "private" / "metrics.sqlite3"

    def legacy(self, *tables):
        values = [1] * 19
        repo_values = [2] * 20
        with closing(engine.connect(self.path, create=True)) as connection, connection:
            if "system_metrics" in tables:
                connection.execute(LEGACY_SYSTEM)
                connection.executemany(
                    "INSERT INTO system_metrics VALUES (NULL," + ",".join("?" * 19) + ")",
                    [values] * 3,
                )
                connection.execute("DELETE FROM system_metrics WHERE id = 3")
            if "repository_metrics" in tables:
                connection.execute(LEGACY_REPOSITORY)
                connection.execute(
                    "INSERT INTO repository_metrics VALUES (NULL," + ",".join("?" * len(repo_values)) + ")",
                    repo_values,
                )
            return {table: [tuple(row) for row in connection.execute(f"SELECT * FROM {table}")] for table in tables}

    def test_fresh_bootstrap_and_retry_identity(self):
        engine.initialise(self.path)
        engine.initialise(self.path)
        system = sample(engine.SYSTEM_FIELDS, cpu_cores=None, network_sent=None)
        repo = sample(engine.REPOSITORY_FIELDS, repository_id="fixture-a")
        self.assertTrue(engine.store_sample("system_metrics", system, path=self.path))
        self.assertFalse(engine.store_sample("system_metrics", dict(system, cpu_percent=99), path=self.path))
        self.assertTrue(engine.store_sample("repository_metrics", repo, path=self.path))
        self.assertFalse(engine.store_sample("repository_metrics", repo, path=self.path))
        self.assertTrue(engine.store_sample("repository_metrics", dict(repo, repository_id="fixture-b"), path=self.path))
        with closing(engine.connect(self.path, read_only=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], engine.SCHEMA_VERSION)
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(tuple(connection.execute("SELECT cpu_percent,cpu_cores FROM system_metrics").fetchone()), (1.0, None))
            self.assertEqual(connection.execute("SELECT count(*) FROM repository_metrics").fetchone()[0], 2)

    def test_partial_and_full_baseline_preservation(self):
        for index, tables in enumerate((("system_metrics",), ("repository_metrics",), tuple(engine.TABLES))):
            with self.subTest(tables=tables):
                self.path = self.path.with_name(f"legacy-{index}.sqlite3")
                before = self.legacy(*tables)
                with self.assertRaises(engine.SchemaError):
                    engine.initialise(self.path)
                with closing(engine.connect(self.path)) as connection:
                    self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)
                engine.migrate(self.path)
                engine.migrate(self.path)
                with closing(engine.connect(self.path, read_only=True)) as connection:
                    for table in engine.TABLES:
                        rows = connection.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
                        original = before.get(table, [])
                        self.assertEqual(len(rows), len(original))
                        for expected, actual in zip(original, rows):
                            self.assertEqual(tuple(actual)[:len(expected)], expected)
                            self.assertIsNone(actual["sample_version"])
                engine.store_sample("system_metrics", sample(engine.SYSTEM_FIELDS), path=self.path)
                if "system_metrics" in tables:
                    with closing(engine.connect(self.path)) as connection:
                        self.assertEqual(connection.execute("SELECT max(id) FROM system_metrics").fetchone()[0], 4)

    def test_migration_rolls_back_if_second_table_fails(self):
        self.legacy("system_metrics", "repository_metrics")
        original_create = engine._create_table

        def fail_on_repository(connection, table, fields):
            if table == "repository_metrics_v1":
                raise sqlite3.OperationalError("synthetic migration failure")
            return original_create(connection, table, fields)

        with patch.object(engine, "_create_table", side_effect=fail_on_repository):
            with self.assertRaisesRegex(sqlite3.OperationalError, "synthetic"):
                engine.migrate(self.path)
        with closing(engine.connect(self.path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT count(*) FROM system_metrics").fetchone()[0], 2)
            self.assertFalse(connection.execute("SELECT name FROM sqlite_schema WHERE name LIKE '%_v1'").fetchall())

    def test_file_wal_reader_and_writer_contention(self):
        engine.initialise(self.path)
        engine.store_sample("system_metrics", sample(engine.SYSTEM_FIELDS), path=self.path)
        with closing(engine.connect(self.path)) as writer, closing(engine.connect(self.path, read_only=True)) as reader:
            with closing(engine.connect(self.path, timeout=0.02)) as challenger:
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("UPDATE system_metrics SET cpu_percent=50")
                self.assertEqual(reader.execute("SELECT cpu_percent FROM system_metrics").fetchone()[0], 1)
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    challenger.execute("BEGIN IMMEDIATE")
                writer.rollback()
                with challenger:
                    challenger.execute("UPDATE system_metrics SET cpu_percent=25")
                self.assertEqual(reader.execute("SELECT cpu_percent FROM system_metrics").fetchone()[0], 25)

    def test_private_files_and_unsafe_existing_paths(self):
        engine.initialise(self.path)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        alias = self.path.with_name("alias.sqlite3")
        alias.symlink_to(self.path)
        with self.assertRaises(PermissionError):
            engine.connect(alias)
        os.chmod(self.path, 0o644)
        with self.assertRaises(PermissionError):
            engine.connect(self.path)
