import fcntl
import json
import socket
import subprocess
import time

from datetime import datetime, timezone
from pathlib import Path

from database.engine import connect
from database.repository import initialise


LOCK_PATH = (
    Path.home() / "backup-infrastructure" / "backup.lock"
)


def restic_json(*arguments):
    result = subprocess.run(
        ["restic", *arguments, "--json"],
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )

    return json.loads(result.stdout)


def collect():
    started = time.monotonic()
    hostname = socket.gethostname()

    raw = restic_json("stats", "--mode", "raw-data")
    logical = restic_json("stats", "--mode", "restore-size")
    snapshots = restic_json("snapshots")

    if not (
        raw["snapshots_count"]
        == logical["snapshots_count"]
        == len(snapshots)
    ):
        raise RuntimeError(
            "Repository changed during collection."
        )

    development = [
        snapshot for snapshot in snapshots
        if snapshot["hostname"] == hostname
        and "development" in (snapshot.get("tags") or [])
    ]

    configuration = [
        snapshot for snapshot in snapshots
        if snapshot["hostname"] == hostname
        and "configuration" in (snapshot.get("tags") or [])
    ]

    def latest(items):
        if not items:
            return {}

        return max(
            items,
            key=lambda item: datetime.fromisoformat(
                item["time"].replace("Z", "+00:00")
            )
        )

    latest_dev = latest(development)
    latest_cfg = latest(configuration)

    classified_ids = {
        item["id"]
        for item in development + configuration
    }

    logical_bytes = logical["total_size"]
    stored_bytes = raw["total_size"]

    saving = (
        (1 - stored_bytes / logical_bytes) * 100
        if logical_bytes else None
    )

    reduction = (
        logical_bytes / stored_bytes
        if stored_bytes else None
    )

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "hostname": hostname,
        "logical_bytes": logical_bytes,
        "stored_bytes": stored_bytes,
        "uncompressed_bytes": raw["total_uncompressed_size"],
        "compression_ratio": raw.get("compression_ratio"),
        "compression_saving": raw.get(
            "compression_space_saving"
        ),
        "overall_saving": saving,
        "reduction_factor": reduction,
        "blob_count": raw["total_blob_count"],
        "file_count": logical["total_file_count"],
        "snapshot_count": len(snapshots),
        "development_count": len(development),
        "configuration_count": len(configuration),
        "other_count": len(snapshots) - len(classified_ids),
        "latest_development_time": latest_dev.get("time"),
        "latest_development_id": latest_dev.get("short_id"),
        "latest_configuration_time": latest_cfg.get("time"),
        "latest_configuration_id": latest_cfg.get("short_id"),
        "collection_seconds": time.monotonic() - started,
    }


def store(metrics):
    connection = connect()

    try:
        columns = ", ".join(metrics.keys())
        placeholders = ", ".join(
            f":{key}" for key in metrics
        )

        connection.execute(
            f"""
            INSERT INTO repository_metrics ({columns})
            VALUES ({placeholders})
            """,
            metrics,
        )

        connection.commit()

    finally:
        connection.close()


def main():
    initialise()

    with LOCK_PATH.open("a") as lock:
        try:
            fcntl.flock(
                lock,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError:
            print("Repository busy. Collection skipped.")
            return

        metrics = collect()
        store(metrics)

    mib = 1024 ** 2

    print("=" * 48)
    print("Vox Observatory | Repository Metrics")
    print("=" * 48)
    print(f"Host:          {metrics['hostname']}")
    print(f"Timestamp:     {metrics['timestamp']}")
    print(f"Snapshots:     {metrics['snapshot_count']}")
    print(f"Development:   {metrics['development_count']}")
    print(f"Configuration: {metrics['configuration_count']}")
    print(f"Other:         {metrics['other_count']}")
    print(f"Logical size:  {metrics['logical_bytes']/mib:.2f} MiB")
    print(f"Stored size:   {metrics['stored_bytes']/mib:.2f} MiB")

    if metrics["overall_saving"] is not None:
        print(f"Space saving:  {metrics['overall_saving']:.2f}%")

    if metrics["reduction_factor"] is not None:
        print(f"Reduction:     {metrics['reduction_factor']:.2f}x")

    print(f"Blobs:         {metrics['blob_count']}")
    print(f"Files:         {metrics['file_count']}")
    print(f"Latest dev:    {metrics['latest_development_id']}")
    print(f"Latest config: {metrics['latest_configuration_id']}")
    print(f"Duration:      {metrics['collection_seconds']:.2f}s")
    print("=" * 48)
    print("Repository metrics stored successfully.")


if __name__ == "__main__":
    main()
