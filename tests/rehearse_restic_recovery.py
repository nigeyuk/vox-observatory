"""Maintainer-run recovery drill using only a disposable local repository."""

from contextlib import closing
from pathlib import Path
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile

from database import backup, engine
from test_database import sample


def rehearse(root):
    recovery = root / "publish" / "observatory-backup.db"
    source = root / "source" / "fixture.sqlite3"
    restore_dir = root / "restore"
    env = {
        "HOME": str(root),
        "PATH": os.defpath,
        "RESTIC_REPOSITORY": str(root / "restic"),
        "RESTIC_PASSWORD": "disposable-fixture-only",
        "RESTIC_CACHE_DIR": str(root / "cache"),
    }

    def restic(*args):
        return subprocess.run(
            ["/usr/bin/restic", *args], env=env, check=True, capture_output=True, text=True, timeout=120,
        ).stdout

    print(restic("version").strip())
    engine.initialise(source)
    original = sample(engine.SYSTEM_FIELDS, cpu_percent=17)
    engine.store_sample("system_metrics", original, path=source)
    counts = backup.backup_database(source, recovery)
    if counts != {"system_metrics": 1, "repository_metrics": 0}:
        raise RuntimeError(f"Unexpected published row counts {counts}")
    restic("init")
    output = restic("--json", "backup", str(recovery))
    records = [json.loads(line) for line in output.splitlines()]
    snapshot_id = next(record["snapshot_id"] for record in records if record["message_type"] == "summary")
    restic("restore", snapshot_id, "--target", str(restore_dir), "--verify")
    restored = restore_dir / recovery.relative_to(recovery.anchor)
    with closing(sqlite3.connect(restored.as_uri() + "?mode=ro", uri=True)) as connection:
        if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RuntimeError("Integrity check failed on the restored database.")
        if connection.execute("SELECT id, cpu_percent FROM system_metrics").fetchall() != [(1, 17.0)]:
            raise RuntimeError("Restored history differs from the synthetic source.")
        if connection.execute("SELECT count(*) FROM repository_metrics").fetchone() != (0,):
            raise RuntimeError("Restored repository sample count is incorrect.")

    resumed = root / "resumed" / "fixture.sqlite3"
    resumed.parent.mkdir(mode=0o700)
    shutil.copy2(restored, resumed)
    engine.initialise(resumed)
    if not engine.store_sample(
        "system_metrics", dict(original, timestamp="2026-01-01T00:00:01+00:00"), path=resumed,
    ):
        raise RuntimeError("Failed to add a sample after recovery.")
    with closing(engine.connect(resumed, read_only=True)) as connection:
        if connection.execute("SELECT count(*) FROM system_metrics").fetchone()[0] != 2:
            raise RuntimeError("Earlier history was lost when collection resumed.")
    print(f"Snapshot {snapshot_id} restored and verified. Historical and resumed sample checks passed.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="vox-recovery-rehearsal-") as directory:
        rehearse(Path(directory))
