from datetime import datetime, timedelta, timezone
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from database import engine
from test_database import sample


NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)
REPOSITORY_A = "a" * 64
REPOSITORY_B = "b" * 64


def setUpModule():
    global dashboard
    cache = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(cache.cleanup)
    environment = patch.dict(os.environ, {"MPLCONFIGDIR": cache.name})
    environment.start()
    unittest.addModuleCleanup(environment.stop)
    from renderers import dashboard


class ReportingTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.database = directory / "data" / "fixture.sqlite3"
        self.reports = directory / "reports"
        engine.initialise(self.database)

    def add(self, table, minutes, **overrides):
        timestamp = (NOW + timedelta(minutes=minutes)).isoformat(timespec="seconds")
        row = sample(engine.TABLES[table], timestamp=timestamp, hostname=dashboard.HOSTNAME, **overrides)
        engine.store_sample(table, row, path=self.database)

    def test_utc_window_rejects_future_and_separates_repositories(self):
        for minutes in (-1441, -1440, -10, 0, 1):
            self.add("system_metrics", minutes)
        self.add("repository_metrics", -180, repository_id=None)
        self.add("repository_metrics", -120, repository_id=REPOSITORY_A)
        self.add("repository_metrics", -60, repository_id=REPOSITORY_B)
        self.add("repository_metrics", 1, repository_id=REPOSITORY_A)
        system, repository = dashboard.load_data(NOW, path=self.database)
        self.assertEqual(len(system), 3)
        self.assertEqual(dashboard.timestamps(system)[-1], NOW)
        self.assertEqual([row["repository_id"] for row in repository], [REPOSITORY_B])
        offset_reference = NOW.astimezone(timezone(timedelta(hours=-5)))
        alternate, _ = dashboard.load_data(offset_reference, path=self.database)
        self.assertEqual([row["id"] for row in system], [row["id"] for row in alternate])

    def test_reads_use_same_wal_snapshot(self):
        self.add("system_metrics", -30)
        self.add("repository_metrics", -65, repository_id=REPOSITORY_A)
        reader = engine.connect(self.database, read_only=True)
        inserted = []

        def on_query(sql):
            if "SELECT repository_id" in sql and not inserted:
                self.add("repository_metrics", -1, repository_id=REPOSITORY_B)
                inserted.append(True)

        reader.set_trace_callback(on_query)
        with patch.object(dashboard, "connect", return_value=reader):
            _, rows = dashboard.load_data(NOW, path=self.database)
        self.assertEqual(inserted, [True])
        self.assertEqual([row["repository_id"] for row in rows], [REPOSITORY_A])
        _, fresh = dashboard.load_data(NOW, path=self.database)
        self.assertEqual([row["repository_id"] for row in fresh], [REPOSITORY_B])

    def test_chart_breaks_gaps_and_preserves_zero(self):
        def row(minutes, value):
            return {"timestamp": (NOW - timedelta(minutes=minutes)).isoformat(), "compression_saving": value}

        rows = [row(240, None), row(180, 0), row(30, 5)]
        times, values = dashboard.chart_series(rows, "compression_saving", dashboard.REPOSITORY_INTERVAL)
        self.assertEqual(times[1], times[2])
        self.assertTrue(math.isnan(values[0]))
        self.assertEqual(values[1], 0)
        self.assertTrue(math.isnan(values[2]))
        self.assertEqual(values[-1], 5)
        self.assertIn("30 min ago (current)", dashboard.coverage(rows, "Repository", dashboard.REPOSITORY_INTERVAL, NOW))
        self.assertIn("Gaps: 1", dashboard.coverage(rows, "Repository", dashboard.REPOSITORY_INTERVAL, NOW))
        self.assertIn("stale", dashboard.coverage(rows[:2], "Repository", dashboard.REPOSITORY_INTERVAL, NOW))
        self.assertIn("No samples", dashboard.coverage([], "Repository", dashboard.REPOSITORY_INTERVAL, NOW))

    def test_agg_render_publishes_private_unique_complete_pngs(self):
        self.add("system_metrics", -30)
        self.add("system_metrics", -5)
        self.add("repository_metrics", -60, repository_id=REPOSITORY_A, compression_saving=None)
        first = dashboard.render_dashboard(as_of=NOW, path=self.database, directory=self.reports)
        second = dashboard.render_dashboard(as_of=NOW, path=self.database, directory=self.reports)
        self.assertNotEqual(first, second)
        for result in (first, second):
            self.assertEqual(result.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(result.stat().st_mode & 0o777, 0o600)
        self.assertEqual(sorted(self.reports.iterdir()), sorted((first, second)))

    def test_failed_render_leaves_no_partial_output(self):
        self.reports.mkdir(mode=0o700)
        existing = self.reports / "previous.png"
        existing.write_bytes(b"previous fixture")
        figure = Mock()
        figure.savefig.side_effect = OSError("synthetic encode error")
        with self.assertRaisesRegex(OSError, "synthetic"):
            dashboard.save_dashboard(figure, self.reports, NOW)
        self.assertEqual(list(self.reports.iterdir()), [existing])
        self.assertEqual(existing.read_bytes(), b"previous fixture")
