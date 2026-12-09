from contextlib import redirect_stdout
from io import StringIO
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from collectors import repository_metrics as repo, system_metrics as system


REPOSITORY_ID = "f" * 64


def snapshot(ident, tags, host="fixture", timestamp="2026-01-01T00:00:00Z"):
    return {"id": ident * 64, "tags": tags, "hostname": host, "time": timestamp}


class RepositoryCollectorTests(unittest.TestCase):
    def collect(self, config, listing, raw=None, logical=None, final_config=None):
        responses = [config, listing]
        if listing:
            responses.extend([raw, logical])
        responses.append(config if final_config is None else final_config)
        with patch.object(repo.socket, "gethostname", return_value="fixture"):
            with patch.object(repo, "restic_json", side_effect=responses) as commands:
                metrics = repo.collect()
        return metrics, [call.args for call in commands.call_args_list]

    def test_empty_repositories_have_zero_counts_and_unknown_efficiency(self):
        for version in (1, 2):
            row, calls = self.collect({"id": REPOSITORY_ID, "version": version}, [])
            self.assertEqual(calls, [("cat", "config"), ("snapshots",), ("cat", "config")])
            self.assertEqual((row["snapshot_count"], row["blob_count"], row["file_count"]), (0, 0, 0))
            self.assertIsNone(row["compression_saving"])
            self.assertIsNone(row["overall_saving"])

    def test_explicit_ids_and_exclusive_classes(self):
        listing = [
            snapshot("e", ["development", "configuration"]),
            snapshot("d", ["configuration"], "remote"),
            snapshot("c", ["configuration"]),
            snapshot("b", ["development"], timestamp="2026-01-01T01:00:00Z"),
            snapshot("a", ["development"], timestamp="2025-12-31T23:00:00-03:00"),
        ]
        config = {"id": REPOSITORY_ID, "version": 2}
        raw = {"snapshots_count": 5, "total_size": 25, "total_uncompressed_size": 25}
        logical = {"snapshots_count": 5, "total_size": 100}
        row, calls = self.collect(config, listing, raw, logical)
        self.assertEqual(calls[2][4:], calls[3][4:])
        self.assertEqual(calls[2][4:], tuple(letter * 64 for letter in "abcde"))
        self.assertEqual(row["repository_id"], REPOSITORY_ID)
        self.assertEqual((row["development_count"], row["configuration_count"], row["other_count"], row["ambiguous_count"]), (2, 1, 2, 1))
        self.assertEqual(row["latest_development_id"], "a" * 64)
        self.assertEqual((row["overall_saving"], row["reduction_factor"], row["compression_saving"]), (75, 4, 0))
        self.assertEqual(row["file_count"], 0)

    def test_format_one_does_not_claim_compression(self):
        config = {"id": REPOSITORY_ID, "version": 1}
        raw = {"snapshots_count": 1, "total_size": 10, "total_blob_count": 1}
        logical = {"snapshots_count": 1, "total_size": 5}
        row, _ = self.collect(config, [snapshot("a", None)], raw, logical)
        self.assertIsNone(row["uncompressed_bytes"])
        self.assertIsNone(row["compression_saving"])
        self.assertEqual(row["overall_saving"], -100)

    def test_malformed_selection_and_drift_fail_closed(self):
        config = {"id": REPOSITORY_ID, "version": 2}
        listing = [snapshot("a", [])]
        stats = {"snapshots_count": 1, "total_size": 5}
        cases = [
            (listing * 2, stats, config, "duplicated"),
            (listing, dict(stats, snapshots_count=0), config, "selected snapshots"),
            (listing, dict(stats, total_size=True), config, "total_size"),
            (listing, stats, dict(config, id="1" * 64), "identity or format changed"),
        ]
        for snapshots, raw, final, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(repo.CollectionError, message):
                self.collect(config, snapshots, raw, stats, final_config=final)

    def test_subprocess_errors_are_sanitized(self):
        with patch.object(repo.subprocess, "run", side_effect=subprocess.CalledProcessError(12, ["restic"], stderr="synthetic secret")):
            with self.assertRaisesRegex(repo.CollectionError, "authentication failed") as error:
                repo.restic_json("snapshots", timeout=5)
        self.assertNotIn("synthetic secret", str(error.exception))
        with patch.object(repo.subprocess, "run", side_effect=subprocess.TimeoutExpired(["restic"], 5)):
            with self.assertRaisesRegex(repo.CollectionError, "timed out"):
                repo.restic_json("snapshots", timeout=5)
        with patch.object(repo.subprocess, "run", return_value=SimpleNamespace(stdout="synthetic invalid JSON")):
            with self.assertRaisesRegex(repo.CollectionError, "invalid JSON"):
                repo.restic_json("snapshots", timeout=5)

    def test_whole_run_deadline_and_snapshot_limit(self):
        config = {"id": REPOSITORY_ID, "version": 2}
        with patch.object(repo.time, "monotonic", side_effect=[0, 0, repo.COLLECTION_TIMEOUT]):
            with patch.object(repo, "restic_json", return_value=config) as read:
                with self.assertRaisesRegex(repo.CollectionError, "timed out"):
                    repo.collect()
        read.assert_called_once_with("cat", "config", timeout=repo.COLLECTION_TIMEOUT)
        with patch.object(repo, "SNAPSHOT_LIMIT", 1):
            with self.assertRaisesRegex(repo.CollectionError, "supported collection limit"):
                self.collect(config, [snapshot("a", []), snapshot("b", [])])

    def test_lock_contention_and_exit_statuses(self):
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "shared.lock"
            with patch.dict(os.environ, {"VOX_OBSERVATORY_REPOSITORY_LOCK": str(lock_path)}):
                with patch.object(repo, "initialise") as initialise, patch.object(repo, "collect") as collect:
                    with lock_path.open("w") as held, redirect_stdout(StringIO()) as stdout:
                        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        with patch.object(repo, "LOCK_TIMEOUT", 0.2):
                            self.assertEqual(repo.main(), 75)
                    self.assertIn("status=skipped", stdout.getvalue())
                    initialise.assert_not_called()
                    collect.assert_not_called()
                    collect.side_effect = repo.CollectionError("synthetic failure")
                    with redirect_stdout(StringIO()) as stdout:
                        self.assertEqual(repo.main(), 1)
                    self.assertIn("status=failed", stdout.getvalue())
                    collect.side_effect = None
                    collect.return_value = dict.fromkeys((
                        "hostname", "timestamp", "snapshot_count", "development_count", "configuration_count",
                        "other_count", "ambiguous_count", "logical_bytes", "stored_bytes", "blob_count", "file_count",
                        "latest_development_id", "latest_configuration_id", "collection_seconds",
                    ), 0) | {"overall_saving": None, "reduction_factor": None}
                    with patch.object(repo, "store", return_value=True), redirect_stdout(StringIO()) as stdout:
                        self.assertEqual(repo.main(), 0)
                    self.assertIn("status=success", stdout.getvalue())

    def test_local_lock_contention_across_processes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            lock = root / "shared.lock"
            database = root / "fixture.sqlite3"
            env = {
                "HOME": str(root),
                "PATH": os.defpath,
                "VOX_OBSERVATORY_DATABASE": str(database),
                "VOX_OBSERVATORY_REPOSITORY_LOCK": str(lock),
                "VOX_OBSERVATORY_RESTIC": str(root / "disabled-restic"),
            }
            with lock.open("w") as held:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-c",
                        (
                            "from collectors import repository_metrics as repo; "
                            "repo.LOCK_TIMEOUT = 0.2; "
                            "raise SystemExit(repo.main())"
                        ),
                    ],
                    env=env,
                    text=True,
                    capture_output=True,
                    timeout=10,
                )
            self.assertEqual(result.returncode, 75)
            self.assertIn("status=skipped", result.stdout)
            self.assertFalse(database.exists())

    def test_lock_acquired_after_temporary_contention(self):
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "shared.lock"

            with patch.dict(os.environ, {
                "VOX_OBSERVATORY_REPOSITORY_LOCK": str(lock_path)
            }):
                with lock_path.open("w") as held:
                    fcntl.flock(held, fcntl.LOCK_EX)

                    def release_lock(_seconds):
                        fcntl.flock(held, fcntl.LOCK_UN)

                    with (
                        patch.object(repo, "LOCK_TIMEOUT", 2),
                        patch.object(
                            repo.time, "sleep",
                            side_effect=release_lock
                        ) as retry,
                        patch.object(repo, "initialise") as initialise,
                        patch.object(
                            repo, "collect", return_value={}
                        ) as collect,
                        patch.object(
                            repo, "store", return_value=False
                        ) as store,
                        redirect_stdout(StringIO()) as stdout,
                    ):
                        self.assertEqual(repo.main(), 75)

                    retry.assert_called_once()
                    initialise.assert_called_once()
                    collect.assert_called_once()
                    store.assert_called_once_with({})
                    self.assertIn(
                        "Sample already recorded.",
                        stdout.getvalue(),
                    )

class SystemCollectorTests(unittest.TestCase):
    def test_unavailable_measurements_and_monotonic_uptime(self):
        api = SimpleNamespace(
            cpu_percent=lambda interval: 25,
            cpu_count=lambda: None,
            virtual_memory=lambda: SimpleNamespace(total=100, available=80, percent=20),
            swap_memory=lambda: SimpleNamespace(total=0, used=0),
            disk_usage=lambda _path: SimpleNamespace(total=100, used=20, percent=21),
            net_io_counters=lambda: None,
            boot_time=lambda: 1000,
        )
        with patch.object(system, "psutil", api), patch.object(system.os, "getloadavg", return_value=(1, 2, 3)):
            with patch.object(system.time, "clock_gettime", return_value=42.8), patch.object(system.time, "time", return_value=900):
                row = system.collect()
            self.assertEqual((row["cpu_cores"], row["network_sent"], row["network_received"], row["uptime_seconds"]), (None, None, None, 42))
            self.assertEqual((row["memory_used"], row["disk_percent"]), (20, 21))
            api.net_io_counters = lambda: SimpleNamespace(bytes_sent=0, bytes_recv=0)
            with patch.object(system.time, "clock_gettime", side_effect=OSError):
                row = system.collect()
            self.assertEqual((row["network_sent"], row["network_received"], row["uptime_seconds"]), (0, 0, None))
