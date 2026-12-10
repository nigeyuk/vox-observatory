from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
import json
from pathlib import Path
import re
import sqlite3
from sys import float_info
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from database import engine as database_engine
from fixtures.synthetic import BASE, HOST, OTHER_REPO, REPO, insert, new_database, stamp
from vox_observatory_web.query import (
    CapacityUnavailable, InvalidQuery, Limits, QueryEngine, QueryLimit, QueryTimeout,
    SourceUnavailable, metric_catalogue,
)
from vox_observatory_web.query import engine


CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
WIDE_METRICS = ("cpu_percent", "cpu_cores", "load_1", "load_5", "load_15", "memory_used",
                "memory_percent", "disk_used", "disk_percent", "uptime_seconds",
                "network_sent_rate", "network_received_rate")


class QueryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = new_database(self.root)
        self.reader = self.query()

    def query(self, *, now=7200, **limits):
        return QueryEngine(self.root, self.path.name, limits=Limits(**limits),
                           clock=lambda: BASE + timedelta(seconds=now))

    def add(self, table, seconds, **fields):
        with closing(database_engine.connect(self.path)) as connection, connection:
            insert(connection, table, seconds, **fields)

    def system(self, *args, **kwargs):
        self.add("system_metrics", *args, **kwargs)

    def repo(self, *args, **kwargs):
        self.add("repository_metrics", *args, **kwargs)

    def series(self, *, start=0, end=1200, metrics=("cpu_percent",), resolution="raw", query=None):
        return (query or self.reader).system_series(
            HOST, start=stamp(start), end=stamp(end), metrics=metrics, resolution=resolution,
        )

    def wide_series(self, query):
        return self.series(end=90 * 86400, metrics=WIDE_METRICS, resolution="auto", query=query)

    def test_empty_missing_and_incompatible_databases(self):
        self.reader.readiness()
        result = self.reader.overview(HOST, repository=REPO).data
        self.assertEqual([result[key]["freshness"] for key in ("system", "repository")], ["missing"] * 2)
        self.assertIsNone(result["system"]["sample"])
        result = self.series().data["series"][0]
        self.assertEqual(result["points"], [])
        self.assertEqual(result["gaps"], [{"from": "2026-01-01T00:00:00Z", "to": "2026-01-01T00:20:00Z"}])
        with closing(database_engine.connect(self.path)) as writer, writer:
            writer.execute("PRAGMA user_version=2")
        with self.assertRaises(SourceUnavailable):
            self.reader.readiness()
        with closing(database_engine.connect(self.path)) as writer, writer:
            writer.execute("PRAGMA user_version=1")
            writer.execute("DROP INDEX idx_repository_timestamp")
        with self.assertRaisesRegex(SourceUnavailable, "range index"):
            self.reader.readiness()
        missing = self.root / "missing.sqlite3"
        with self.assertRaises(SourceUnavailable):
            QueryEngine(self.root, missing.name).readiness()
        self.assertFalse(missing.exists())

    def test_rejects_integer_primary_key_desc_without_rowid_alias(self):
        path = self.path.with_name("incompatible.sqlite3")
        with closing(database_engine.connect(self.path, read_only=True)) as normal:
            statements = normal.execute("SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL "
                                        "AND name NOT LIKE 'sqlite_%' ORDER BY type DESC").fetchall()
        with closing(database_engine.connect(path, create=True)) as writer, writer:
            for row in statements:
                sql = row["sql"]
                if row["name"] == "system_metrics":
                    sql = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "INTEGER PRIMARY KEY DESC")
                writer.execute(sql)
            writer.execute("PRAGMA user_version=1")
            insert(writer, "system_metrics", 0, version=None)
            insert(writer, "system_metrics", 0, version=None, id=4)
        reader = QueryEngine(self.root, path.name)
        for operation in (reader.readiness, lambda: reader.overview(HOST)):
            with self.assertRaisesRegex(SourceUnavailable, "row identity"):
                operation()

    def test_requires_matching_native_identity_indexes(self):
        for table, replacement in (
            ("system_metrics", None),
            ("system_metrics", "CREATE UNIQUE INDEX idx_system_metrics_sample_identity "
             "ON system_metrics (hostname, timestamp) WHERE sample_version IS NULL"),
            ("repository_metrics", "CREATE UNIQUE INDEX idx_repository_metrics_sample_identity "
             "ON repository_metrics (hostname, timestamp, repository_id) WHERE sample_version = 1"),
        ):
            with self.subTest(table=table, replacement=replacement):
                with TemporaryDirectory(dir=self.root) as directory:
                    root = Path(directory)
                    path = new_database(root)
                    with closing(database_engine.connect(path)) as writer, writer:
                        writer.execute(f"DROP INDEX idx_{table}_sample_identity")
                        if replacement:
                            writer.execute(replacement)
                    with self.assertRaisesRegex(SourceUnavailable, "sample identity index"):
                        QueryEngine(root, path.name).readiness()

    def test_invalid_row_identity_is_diagnosed_before_ranking(self):
        for ident in (None, "4", 4.0, 2**63):
            with self.subTest(ident=ident):
                diagnostics = Counter()
                row = {"id": ident, "timestamp": stamp(0).encode(), "sample_version": 1}
                self.assertIsNone(self.reader._candidate(row, diagnostics))
                self.assertEqual(diagnostics, {"invalid_row_id": 1})

    def test_read_only_and_source_preservation(self):
        self.system(0)
        before = self.path.read_bytes()
        budget = engine._Budget(Limits())

        def read(connection, _diagnostics):
            self.assertEqual(connection.execute("PRAGMA query_only").fetchone()[0], 1)
            self.assertEqual(connection.execute("PRAGMA trusted_schema").fetchone()[0], 0)
            self.assertTrue(connection.in_transaction)
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("CREATE TEMP TABLE forbidden (value INTEGER)")
            connection.execute("PRAGMA query_only=OFF")
            with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                connection.execute("DELETE FROM system_metrics")

        self.reader._read(budget, read)
        self.reader.overview(HOST)
        self.assertEqual(before, self.path.read_bytes())

    def test_fixture_paths_fail_closed(self):
        sibling = self.root / "isolated"
        sibling.mkdir(mode=0o700)
        alias = self.root / "alias.sqlite3"
        alias.symlink_to(self.path)
        for path in (alias, sibling / ".." / self.path.name):
            with self.subTest(path=path.name), self.assertRaises(SourceUnavailable):
                QueryEngine(self.root, path).readiness()
        with self.assertRaises(SourceUnavailable):
            QueryEngine(sibling, self.path)
        self.path.chmod(0o644)
        with self.assertRaises(SourceUnavailable):
            self.reader.readiness()

    def test_freshness_exact_boundaries_exclude_future_samples(self):
        self.system(6750)
        self.system(7202)
        self.repo(1800)
        for now, expected in ((7200, "current"), (7201, "stale")):
            with self.subTest(now=now):
                result = self.query(now=now).overview(HOST, repository=REPO).data
                self.assertEqual(result["system"]["freshness"], expected)
                self.assertEqual(result["repository"]["freshness"], expected)
                self.assertEqual(result["system"]["sample"]["observed_at"], "2026-01-01T01:52:30Z")

    def test_offset_ranges_duplicate_preference_and_malformed_timestamp(self):
        self.system(0, cpu_percent=0)
        self.system(0, timestamp="2025-12-31T10:00:00-14:00", version=None, cpu_percent=70)
        self.system(300, timestamp="2026-01-01T15:05:00+15:00", version=None, cpu_percent=2)
        self.system(300, timestamp="2026-01-01T00:05:00Z", version=None, cpu_percent=3)
        self.system(300, timestamp="2026-01-01T00:05:00", cpu_percent=80)
        self.system(600, cpu_percent=10)
        result = self.reader.system_series(
            HOST, start="2025-12-31T19:00:00-05:00", end="2026-01-01T01:10:00+01:00",
            metrics=("cpu_percent",), resolution="raw",
        )
        self.assertEqual([point["value"] for point in result.data["series"][0]["points"]], [0.0, 3.0])
        self.assertEqual(result.diagnostics["duplicate_observation"], 2)
        self.assertEqual(result.diagnostics["invalid_timestamp"], 1)
        self.assertEqual(self.query(now=300).overview(HOST).data["system"]["sample"]["values"]["cpu_percent"], 3.0)
        for malformed in ("2026-01-01T00:00:00", "2026-01-01T00:00:00+00:60",
                          "2026-01-01T00:00:00.001Z", "2026-01-01 00:00:00Z"):
            with self.subTest(malformed=malformed), self.assertRaises(InvalidQuery):
                self.reader.system_series(HOST, start=malformed, end=stamp(1200),
                                          metrics=("cpu_percent",), resolution="raw")

    def test_large_integers_zero_null_and_invalid_values(self):
        limit = 2**53 + 7
        self.system(0, network_sent=limit, network_received=None, cpu_percent=0)
        self.system(300, network_sent=limit + 2, network_received="malformed", cpu_percent=1)
        result = self.series(end=600, metrics=("network_sent", "network_received", "cpu_percent"))
        sent, received, cpu = result.data["series"]
        self.assertEqual([point["value"] for point in sent["points"]], [str(limit), str(limit + 2)])
        self.assertEqual(received["points"], [])
        self.assertEqual(cpu["points"][0]["value"], 0.0)
        self.assertEqual(result.diagnostics, {"unavailable_value": 1, "invalid_value": 1})
        self.assertNotIn("malformed", repr(result))

    def test_invalid_utf8_observation_never_contributes_to_history_or_freshness(self):
        for second, cpu in ((0, 10), (300, 90), (600, 20)):
            self.system(second, cpu_percent=cpu)
        with closing(database_engine.connect(self.path)) as connection, connection:
            connection.execute("UPDATE system_metrics SET timestamp=CAST(? AS TEXT) WHERE timestamp=?",
                               (stamp(300).encode() + b"\xff", stamp(300)))
        raw = self.series(end=900)
        self.assertEqual(raw.diagnostics, {"invalid_timestamp": 1})
        self.assertEqual([point["value"] for point in raw.data["series"][0]["points"]], [10.0, 20.0])
        buckets = self.series(end=900, resolution="1h").data["series"][0]
        self.assertEqual(buckets["points"][0]["value"], 15.0)
        self.assertEqual(buckets["points"][0]["count"], 2)
        overview = self.query(now=500).overview(HOST)
        self.assertEqual(overview.diagnostics["invalid_timestamp"], 1)
        self.assertEqual(overview.data["system"]["freshness"], "stale")
        self.assertEqual(overview.data["system"]["sample"]["observed_at"], "2026-01-01T00:00:00Z")

    def test_invalid_utf8_optional_snapshot_metadata_preserves_the_observation(self):
        self.repo(0, stored_bytes=10, latest_development_time=stamp(-300))
        self.repo(300, stored_bytes=20, latest_configuration_time=stamp(0))
        with closing(database_engine.connect(self.path)) as connection, connection:
            connection.execute("UPDATE repository_metrics SET latest_development_time=CAST(? AS TEXT) "
                               "WHERE timestamp=?", (b"2026-01-01\xff", stamp(300)))
        overview = self.query(now=400).overview(HOST, repository=REPO)
        self.assertEqual(overview.diagnostics["invalid_value"], 1)
        self.assertEqual(overview.data["repository"]["freshness"], "current")
        values = overview.data["repository"]["sample"]["values"]
        self.assertEqual(values["stored_bytes"], "20")
        self.assertIsNone(values["latest_development_time"])
        self.assertEqual(values["latest_configuration_time"], "2026-01-01T00:00:00Z")
        older = self.query(now=200).overview(HOST, repository=REPO).data
        self.assertEqual(older["repository"]["sample"]["values"]["latest_development_time"],
                         "2025-12-31T23:55:00Z")

    def test_repository_scope_observer_and_unknown_legacy_identity(self):
        self.repo(0, stored_bytes=10)
        self.repo(0, repository_id=OTHER_REPO, stored_bytes=20)
        self.repo(0, version=None, stored_bytes=30)
        self.repo(0, hostname="different-observer", stored_bytes=40)
        self.repo(3600, repository_id=OTHER_REPO, stored_bytes=50)
        self.repo(600, repository_id=REPO, latest_development_time="2026-01-01T01:00:00.123456+01:00")
        for repository, expected in ((REPO, "10"), (OTHER_REPO, "20"), (None, "30")):
            with self.subTest(repository=repository):
                data = self.reader.repository_series(
                    HOST, repository, start=stamp(0), end=stamp(600),
                    metrics=("stored_bytes",), resolution="raw",
                ).data
                self.assertEqual([point["value"] for point in data["series"][0]["points"]], [expected])
        self.assertIsNone(self.reader.overview(HOST).data["repository"])
        legacy = self.reader.overview(HOST, repository=None).data["repository"]["sample"]
        self.assertIsNone(legacy["values"]["repository_format"])
        identified = self.reader.overview(HOST, repository=REPO).data["repository"]["sample"]
        self.assertEqual(identified["values"]["latest_development_time"], "2026-01-01T00:00:00Z")

    def test_aggregated_bucket_contains_gap_and_observations_on_both_sides(self):
        for minute, cpu in ((0, 10), (5, 20), (15, 40), (20, 50)):
            self.system(minute * 60, cpu_percent=cpu)
        self.system(180, network_sent=0)
        result = self.series(end=1500, metrics=("cpu_percent", "network_sent"), resolution="1h")
        cpu, network = result.data["series"]
        self.assertEqual(cpu["points"], [{"at": "2026-01-01T00:00:00Z", "value": 24.2,
                                           "count": 5, "min": 1.0, "max": 50.0}])
        self.assertEqual(cpu["gaps"], [{"from": "2026-01-01T00:05:00Z", "to": "2026-01-01T00:15:00Z"}])
        self.assertEqual(network["points"][0]["value"], "0")
        self.assertEqual(network["gaps"], [{"from": "2026-01-01T00:00:00Z", "to": "2026-01-01T00:25:00Z"}])

    def test_bucket_mean_remains_finite_for_extreme_source_values(self):
        for at in (0, 300, 600):
            self.system(at, load_1=float_info.max)
        result = self.series(metrics=("load_1",), resolution="1h").data["series"][0]
        self.assertEqual(result["points"][0]["value"], float_info.max)

    def test_network_raw_ranges_and_bucket_overlap(self):
        self.system(0, network_sent=2**53, boot_time=1)
        self.system(300, network_sent=2**53 + 300, boot_time=1)
        self.system(600, network_sent=2**53 + 1200, boot_time=1)
        self.system(900, network_sent=2**53 + 2100, boot_time=1)
        raw = self.series(start=240, end=600, metrics=("network_sent_rate",)).data["series"][0]
        self.assertEqual([point["value"] for point in raw["points"]], [1.0])
        self.assertEqual(raw["gaps"], [{"from": "2026-01-01T00:05:00Z", "to": "2026-01-01T00:10:00Z"}])
        first_at_start = self.series(start=300, end=600, metrics=("network_sent_rate",)).data["series"][0]
        self.assertEqual([point["value"] for point in first_at_start["points"]], [1.0])
        together = self.series(start=240, end=600, metrics=("network_sent_rate", "network_sent"),
                               resolution="15m").data["series"]
        rate = together[0]
        self.assertAlmostEqual(rate["points"][0]["value"], 8 / 3)
        self.assertEqual((rate["points"][0]["count"], rate["points"][0]["min"], rate["points"][0]["max"]), (2, 1.0, 3.0))
        self.assertEqual(rate["gaps"], [])
        self.assertEqual(together[1]["points"][0]["value"], str(2**53 + 300))
        no_lookahead = self.series(start=300, end=500, metrics=("network_sent_rate",),
                                   resolution="5m").data["series"][0]
        self.assertEqual(no_lookahead["points"], [])

    def test_network_invalid_intervals_missing_reset_reboot_and_gap(self):
        for at, counter, boot in ((0, 500, 1), (300, None, 1), (600, 1000, 1), (900, 10, 1),
                                  (1200, 310, 1), (1500, 610, 2), (1800, 910, 2),
                                  (2400, 1210, 2), (2700, 1210, 2)):
            self.system(at, network_sent=counter, boot_time=boot)
        result = self.series(end=3000, metrics=("network_sent_rate",)).data["series"][0]
        self.assertEqual([point["value"] for point in result["points"]],
                         [None, None, None, None, 1.0, None, 1.0, None, 0.0])
        gaps = [(gap["from"][11:16], gap["to"][11:16]) for gap in result["gaps"]]
        self.assertEqual(gaps, [("00:00", "00:15"), ("00:20", "00:25"), ("00:30", "00:40"), ("00:45", "00:50")])

    def test_network_rate_weights_intervals_split_across_buckets(self):
        self.system(0, network_sent=0, boot_time=1)
        self.system(400, network_sent=400, boot_time=1)
        self.system(800, network_sent=1600, boot_time=1)
        self.system(1000, network_sent=5600, boot_time=1)
        result = self.series(start=100, end=800, metrics=("network_sent_rate",),
                             resolution="5m").data["series"][0]
        self.assertEqual([point["count"] for point in result["points"]], [1, 2, 1])
        self.assertEqual([point["value"] for point in result["points"]][::2], [1.0, 3.0])
        self.assertAlmostEqual(result["points"][1]["value"], 7 / 3)
        self.assertEqual(result["gaps"], [])

    def test_validates_ranges_resolutions_identifiers_and_read_budgets(self):
        with self.assertRaises(InvalidQuery):
            self.series(start=1200, end=1200)
        with self.assertRaises(InvalidQuery):
            self.series(end=7201)
        for metrics in (("boot_time",), ("stored_bytes",), ("cpu_percent", "cpu_percent"), ("load_1; DROP TABLE",)):
            with self.subTest(metrics=metrics), self.assertRaises(InvalidQuery):
                self.series(metrics=metrics)
        with self.assertRaises(InvalidQuery):
            self.reader.repository_series(HOST, REPO, start=stamp(0), end=stamp(1200),
                                          metrics=("stored_bytes",), resolution="5m")
        unused_host = "unknown' OR 1=1 --"
        self.system(0)
        self.system(300)
        self.assertEqual(self.reader.overview(unused_host).data["system"]["freshness"], "missing")
        with self.assertRaises(QueryLimit):
            self.series(query=self.query(rows=1))
        with self.assertRaises(QueryLimit):
            self.series(query=self.query(points=1))
        with self.assertRaises(QueryLimit):
            self.series(query=self.query(range_seconds=100))
        with self.assertRaises(QueryLimit):
            self.series(metrics=("load_1", "load_5"), query=self.query(metrics=1))
        with self.assertRaises(QueryLimit):
            self.series(query=self.query(result_bytes=32))
        with self.assertRaises(QueryLimit):
            self.series(resolution="5m", query=self.query(points=1))
        result = self.series(resolution="auto", query=self.query(points=2))
        self.assertEqual(result.data["bucket_seconds"], 900)
        self.assertEqual(self.series(query=self.query(rows=2)).data["series"][0]["points"][0]["value"], 1.0)

    def test_absolute_limits_cannot_be_increased(self):
        limits = Limits()
        for name in limits.__dataclass_fields__:
            for value in (getattr(limits, name) + 1, -1, True, float("inf")):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    Limits(**{name: value})
        with self.assertRaises(TypeError):
            QueryEngine(self.root, self.path.name, limits=object())

    def test_admission_and_shared_reader_limit(self):
        reader = self.query(readers=1, admission_ms=15, deadline_ms=100)
        reader._readers.acquire()
        try:
            started = monotonic()
            with self.assertRaises(CapacityUnavailable):
                reader.readiness()
            self.assertLess(monotonic() - started, 0.09)
        finally:
            reader._readers.release()
        with reader._readers:
            with self.assertRaises(QueryTimeout):
                # Verify admission cannot consume more than the whole query budget.
                budget = engine._Budget(Limits(admission_ms=100, deadline_ms=12))
                with budget.admission(reader._readers):
                    self.fail("Admission succeeded with no available capacity.")
        engine.PROCESS_READERS.acquire()
        engine.PROCESS_READERS.acquire()
        try:
            with self.assertRaises(CapacityUnavailable):
                self.query(admission_ms=0).readiness()
        finally:
            engine.PROCESS_READERS.release()
            engine.PROCESS_READERS.release()
        reader.readiness()

    def test_expensive_classification_accounts_for_cadence_metrics_and_rate_work(self):
        for scope, days, keys, expected in (
            ("system", 1, WIDE_METRICS, False),
            ("system", 90, ("cpu_percent",), False),
            ("system", 30, WIDE_METRICS, True),
            ("system", 90, WIDE_METRICS, True),
            ("repository", 90, ("logical_bytes", "stored_bytes", "snapshot_count"), False),
        ):
            with self.subTest(scope=scope, days=days, keys=keys):
                lookback = 450 if any(key.endswith("_rate") for key in keys) else 0
                self.assertIs(engine._expensive_history(scope, (days + 2) * 86400 + lookback, keys,
                                                        engine._source_keys(keys)), expected)

    def test_waiting_wide_query_keeps_ordinary_reader_capacity_available(self):
        self.system(0, cpu_percent=8)
        reader = self.query(now=90 * 86400)
        other_reader = self.query(now=90 * 86400, readers=1)
        first_read, release, second_waiting = Event(), Event(), Event()
        original_read = reader._read
        original_acquire = engine.EXPENSIVE_HISTORY.acquire

        def hold_first(*args):
            if not first_read.is_set():
                first_read.set()
                if not release.wait(timeout=1):
                    self.fail("The first wide query was not released.")
            return original_read(*args)

        def signal_second(*args, **kwargs):
            second_waiting.set()
            return original_acquire(*args, **kwargs)

        with ThreadPoolExecutor(2) as pool:
            try:
                with patch.object(reader, "_read", side_effect=hold_first):
                    first = pool.submit(self.wide_series, reader)
                    self.assertTrue(first_read.wait(timeout=0.8))
                    with patch.object(engine.EXPENSIVE_HISTORY, "acquire", side_effect=signal_second):
                        second = pool.submit(self.wide_series, other_reader)
                        self.assertTrue(second_waiting.wait(timeout=0.8))
                        # The first wide request holds a reader on this same engine.
                        overview = reader.overview(HOST).data
                        self.assertEqual(overview["system"]["sample"]["values"]["cpu_percent"], 8.0)
                        self.assertEqual(other_reader.overview(HOST).data, overview)
                        with self.assertRaises(CapacityUnavailable):
                            second.result(timeout=0.8)
                        self.assertFalse(first.done())
                    release.set()
                    self.assertEqual(first.result(timeout=0.8).data["bucket_seconds"], 21600)
            finally:
                release.set()
        self.assertEqual(self.wide_series(other_reader).data["bucket_seconds"], 21600)

    def test_expensive_admission_shares_deadline_and_releases_permits(self):
        with engine.EXPENSIVE_HISTORY:
            with self.assertRaises(QueryTimeout):
                self.wide_series(self.query(now=90 * 86400, deadline_ms=15))
        reader = self.query(now=90 * 86400, admission_ms=0)
        engine.PROCESS_READERS.acquire()
        engine.PROCESS_READERS.acquire()
        try:
            with self.assertRaises(CapacityUnavailable):
                self.wide_series(reader)
        finally:
            engine.PROCESS_READERS.release()
            engine.PROCESS_READERS.release()
        for failure in (SourceUnavailable, QueryTimeout, KeyboardInterrupt):
            with self.subTest(failure=failure), patch.object(reader, "_read", side_effect=failure):
                with self.assertRaises(failure):
                    self.wide_series(reader)
        self.assertEqual(self.wide_series(reader).data["bucket_seconds"], 21600)

    def test_busy_budget_and_overall_deadline(self):
        with closing(database_engine.connect(self.path)) as writer:
            writer.execute("PRAGMA journal_mode=DELETE")
            writer.execute("BEGIN EXCLUSIVE")
            started = monotonic()
            with self.assertRaisesRegex(SourceUnavailable, "busy"):
                self.query(busy_ms=12, deadline_ms=100).readiness()
            self.assertLess(monotonic() - started, 0.09)
            with self.assertRaises(QueryTimeout):
                self.query(busy_ms=250, deadline_ms=15).readiness()
            writer.rollback()
        self.reader.readiness()

    def test_busy_retry_counts_candidates_across_attempts_and_discards_diagnostics(self):
        self.system(0, timestamp="2026-01-01T00:00:00")
        self.system(300, cpu_percent=20)
        self.system(600, cpu_percent=30)
        for limit in (3, 5):
            with self.subTest(limit=limit):
                reader = self.query(rows=limit)
                original_rows = reader._rows
                connections = []

                def retry_rows(connection, *args):
                    connections.append(connection)
                    rows = iter(original_rows(connection, *args))
                    if len(connections) == 1:
                        yield next(rows)
                        yield next(rows)
                        error = sqlite3.OperationalError("Synthetic busy after two candidates")
                        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
                        raise error
                    yield from rows

                with patch.object(reader, "_rows", side_effect=retry_rows):
                    if limit == 3:
                        with self.assertRaisesRegex(QueryLimit, "Candidate row limit"):
                            self.series(query=reader)
                    else:
                        result = self.series(query=reader)
                        self.assertEqual(result.diagnostics, {"invalid_timestamp": 1})
                        self.assertEqual([p["value"] for p in result.data["series"][0]["points"]], [20.0, 30.0])
                self.assertEqual(len(connections), 2)
                for connection in connections:
                    with self.assertRaises(sqlite3.ProgrammingError):
                        connection.execute("SELECT 1")
                reader.readiness()

    def test_sql_progress_interrupt_cleans_connection_and_admission(self):
        reader = self.query(deadline_ms=30, readers=1)
        connections = []

        def long_read(connection, *_args):
            connections.append(connection)
            connection.execute("WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL "
                               "SELECT x+1 FROM n WHERE x < 50000000) SELECT sum(x) FROM n").fetchone()

        with patch.object(reader, "_latest", side_effect=long_read):
            with self.assertRaises(QueryTimeout):
                reader.overview(HOST)
        self.assertEqual(len(connections), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            connections[0].execute("SELECT 1")
        reader.readiness()

    def test_result_processing_deadline(self):
        reader = self.query(deadline_ms=50)
        self.system(0)

        def delayed_series(*args):
            sleep(0.06)
            args[-1]()

        with patch.object(engine, "build_series", side_effect=delayed_series), self.assertRaises(QueryTimeout):
            self.series(query=reader)
        reader.readiness()

    def test_overview_remains_consistent_during_writes_and_online_backup(self):
        self.system(0, cpu_percent=10)
        self.repo(0, stored_bytes=20)
        writer_go, backup_started, release_backup = Event(), Event(), Event()
        worker_errors = []
        original = self.reader._latest
        backup_path = self.root / "backup.sqlite3"

        def run_writer_and_backup():
            try:
                if not writer_go.wait(3):
                    raise RuntimeError("Reader did not open its transaction.")
                with closing(database_engine.connect(self.path)) as writer, writer:
                    insert(writer, "system_metrics", 300, cpu_percent=30)
                    insert(writer, "repository_metrics", 300, stored_bytes=40)

                def progress(*_args):
                    backup_started.set()
                    if not release_backup.wait(3):
                        raise RuntimeError("Reader did not finish while backup was active.")

                with closing(database_engine.connect(self.path, read_only=True)) as source, closing(sqlite3.connect(backup_path)) as target:
                    source.backup(target, pages=1, progress=progress)
            except BaseException as error:
                worker_errors.append(error)
                backup_started.set()

        def interleave(connection, budget, diagnostics, scope, host, repository, now):
            data = original(connection, budget, diagnostics, scope, host, repository, now)
            if scope == "system":
                writer_go.set()
                self.assertTrue(backup_started.wait(0.8))
            return data

        worker = Thread(target=run_writer_and_backup)
        worker.start()
        try:
            with patch.object(self.reader, "_latest", side_effect=interleave):
                result = self.reader.overview(HOST, repository=REPO).data
        finally:
            writer_go.set()
            release_backup.set()
            worker.join(timeout=4)
        self.assertFalse(worker.is_alive())
        self.assertEqual(worker_errors, [])
        self.assertEqual(result["system"]["sample"]["values"]["cpu_percent"], 10.0)
        self.assertEqual(result["repository"]["sample"]["values"]["stored_bytes"], "20")
        latest = self.reader.overview(HOST, repository=REPO).data
        self.assertEqual(latest["system"]["sample"]["values"]["cpu_percent"], 30.0)
        self.assertEqual(latest["repository"]["sample"]["values"]["stored_bytes"], "40")
        with closing(sqlite3.connect(backup_path)) as copy:
            self.assertEqual(copy.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM repository_metrics").fetchone()[0], 2)

    def test_contract_metric_catalogue_matches_query_metadata(self):
        actual = json.loads((CONTRACTS / "metrics-v1.json").read_text())
        self.assertEqual(actual, metric_catalogue())
        contract = json.loads((CONTRACTS / "openapi-v1.yaml").read_text())
        self.assertEqual(contract["openapi"], "3.1.0")
        self.assertEqual(len(contract["paths"]), 8)
        self.assertTrue(all(set(entry) == {"get"} for entry in contract["paths"].values()))
        for scope, path in (("system", "/api/v1/hosts/{host}/system/series"),
                            ("repository", "/api/v1/hosts/{host}/repositories/{repository}/series")):
            parameters = contract["paths"][path]["get"]["parameters"]
            self.assertEqual({item["name"] for item in parameters if item["in"] == "query" and item["required"]},
                             {"from", "to", "metrics", "resolution"})
            metric_parameter = next(parameter for parameter in parameters if parameter["name"] == "metrics")
            self.assertEqual(metric_parameter["schema"]["items"]["enum"],
                             [metric["key"] for metric in metric_catalogue(scope) if metric["series"]])

    def test_contract_allows_response_additions_with_known_fields_still_typed(self):
        contract = json.loads((CONTRACTS / "openapi-v1.yaml").read_text())
        schemas = contract["components"]["schemas"]
        metric = schemas["MetricDefinition"]
        self.assertIn("key", metric["required"])
        self.assertEqual(metric["properties"]["key"]["$ref"], "#/components/schemas/MetricKey")
        self.assertIsNotNone(re.fullmatch(schemas["MetricKey"]["pattern"], "future_example_metric"))
        self.assertEqual(metric["properties"]["encoding"]["enum"], ["number", "decimal_integer", "utc_timestamp"])
        self.assertEqual(schemas["Point"]["properties"]["count"]["type"], "integer")

        def check_response_shape(value):
            if isinstance(value, dict):
                if value.get("type") == "object":
                    self.assertTrue(value.get("additionalProperties", True))
                    self.assertLessEqual(set(value["required"]), value["properties"].keys())
                if "$ref" in value:
                    self.assertIn(value["$ref"].rsplit("/", 1)[1], schemas)
                for child in value.values():
                    check_response_shape(child)
            elif isinstance(value, list):
                for child in value:
                    check_response_shape(child)

        check_response_shape(schemas)
        for path in contract["paths"].values():
            check_response_shape(path["get"]["responses"])
        with self.assertRaises(InvalidQuery):
            self.series(metrics=("future_example_metric",))

    def test_contract_upper_boundary_example_matches_query_output(self):
        contract = json.loads((CONTRACTS / "openapi-v1.yaml").read_text())
        system = contract["paths"]["/api/v1/hosts/{host}/system/series"]["get"]
        repository = contract["paths"]["/api/v1/hosts/{host}/repositories/{repository}/series"]["get"]
        parameters = {item["name"]: item for item in system["parameters"]}
        self.assertIn("solely to close a valid interval", parameters["to"]["description"])
        self.assertIn("Raw observations and gauges exclude the upper bound", system["description"])
        repository_end = next(item for item in repository["parameters"] if item["name"] == "to")
        self.assertEqual(repository_end["description"], "Exclusive end at or before as_of.")

        example = system["responses"]["200"]["content"]["application/json"]["examples"]["networkRateUpperBoundary"]
        for second, delta in ((0, 0), (300, 600), (600, 1800)):
            self.system(second, network_sent=2**53 + delta, boot_time=1)
        result = self.reader.system_series(HOST, start=parameters["from"]["example"],
                                           end=parameters["to"]["example"],
                                           metrics=parameters["metrics"]["example"],
                                           resolution=parameters["resolution"]["example"])
        self.assertEqual(result.data, example["value"]["data"])
        self.assertEqual(result.as_of, example["value"]["meta"]["as_of"])

    def test_lexical_candidate_ranges_use_existing_indexes(self):
        with closing(database_engine.connect(self.path, read_only=True)) as connection:
            for scope, key, parameters, expected in (
                ("system", "cpu_percent", (HOST, stamp(-86400), stamp(86400), 3),
                 "idx_system_host_timestamp"),
                ("repository", "stored_bytes", (HOST, REPO, stamp(-86400), stamp(86400), 3),
                 "idx_repository_timestamp"),
            ):
                with self.subTest(scope=scope):
                    sql = engine._select_sql(scope, (key,))
                    plan = connection.execute("EXPLAIN QUERY PLAN " + sql, parameters).fetchall()
                    self.assertTrue(any(expected in row["detail"] and "timestamp>? AND timestamp<?" in row["detail"]
                                        for row in plan))


if __name__ == "__main__":
    unittest.main()
