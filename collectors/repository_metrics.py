import fcntl
import json
import math
import os
import re
import socket
import sqlite3
import stat
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from database.engine import SchemaError, initialise, store_sample


LOCK_PATH = Path.home() / "backup-infrastructure" / "backup.lock"
RESTIC_COMMAND = "/usr/bin/restic"
COLLECTION_TIMEOUT = 300
LOCK_TIMEOUT = 300
LOCK_RETRY_INTERVAL = 1.0
SNAPSHOT_LIMIT = 10_000
RESTIC_ID = re.compile(r"[0-9a-f]{64}")


class CollectionError(RuntimeError):
    pass


class RepositoryBusy(CollectionError):
    pass


def restic_json(*arguments, timeout):
    command = os.environ.get("VOX_OBSERVATORY_RESTIC") or RESTIC_COMMAND
    if not Path(command).is_absolute():
        raise CollectionError("Restic executable path must be absolute.")
    try:
        result = subprocess.run(
            [command, "--json", *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=True,
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise CollectionError("Restic collection timed out.") from None
    except subprocess.CalledProcessError as exc:
        if exc.returncode == 11:
            raise RepositoryBusy("Restic repository is locked.") from None
        reasons = {10: "repository unavailable", 12: "authentication failed"}
        reason = reasons.get(exc.returncode, "command failed")
        raise CollectionError(f"Restic {arguments[0]}: {reason} (exit {exc.returncode}).") from None
    except (json.JSONDecodeError, UnicodeError):
        raise CollectionError(f"Restic {arguments[0]} returned invalid JSON.") from None
    except OSError:
        raise CollectionError("Could not launch Restic. Check executable and snapshot argument limits.") from None


def _repository_config(config):
    if not isinstance(config, dict):
        raise CollectionError("Restic repository config has an unexpected shape.")
    repository_id, version = config.get("id"), config.get("version")
    if not isinstance(repository_id, str) or not RESTIC_ID.fullmatch(repository_id):
        raise CollectionError("Restic repository ID is invalid.")
    if type(version) is not int or version not in {1, 2}:
        raise CollectionError("Restic repository format is unsupported.")
    return repository_id, version


def _snapshot_list(payload):
    if not isinstance(payload, list):
        raise CollectionError("Restic snapshot listing has an unexpected shape.")
    if len(payload) > SNAPSHOT_LIMIT:
        raise CollectionError("Snapshot selection exceeds the supported collection limit.")
    by_id = {}
    for snapshot in payload:
        if not isinstance(snapshot, dict):
            raise CollectionError("Restic snapshot listing has an invalid entry.")
        ident = snapshot.get("id")
        if not isinstance(ident, str) or not RESTIC_ID.fullmatch(ident) or ident in by_id:
            raise CollectionError("Restic snapshot ID is invalid or duplicated.")
        tags = snapshot.get("tags")
        if tags is None:
            tags = []
        if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
            raise CollectionError("Restic snapshot tags are invalid.")
        host, timestamp = snapshot.get("hostname"), snapshot.get("time")
        if not isinstance(host, str) or not isinstance(timestamp, str):
            raise CollectionError("Restic snapshot metadata is incomplete.")
        try:
            parsed = datetime.fromisoformat(timestamp)
            if parsed.utcoffset() is None:
                raise ValueError
        except ValueError:
            raise CollectionError("Restic snapshot time is invalid.") from None
        by_id[ident] = (host, frozenset(tags), parsed)
    return by_id


def _stat_value(stats, key, *, default=None, required=False):
    value = stats.get(key, default)
    if value is None and not required and key not in stats:
        return None
    if type(value) is not int or not 0 <= value < 2**63:
        raise CollectionError(f"Restic stats field {key} is invalid or missing.")
    return value


def _compression_stat(stats, key):
    if key not in stats:
        return None
    value = stats[key]
    if type(value) not in {int, float} or abs(value) >= 2**63 or not math.isfinite(value):
        raise CollectionError(f"Restic stats field {key} is invalid.")
    return value


def collect():
    started = time.monotonic()
    hostname = socket.gethostname()

    def read(*arguments):
        remaining = COLLECTION_TIMEOUT - (time.monotonic() - started)
        if remaining <= 0:
            raise CollectionError("Restic collection timed out.")
        return restic_json(*arguments, timeout=remaining)

    identity = _repository_config(read("cat", "config"))
    repository_id, version = identity
    snapshots = _snapshot_list(read("snapshots"))
    count = len(snapshots)
    raw = logical = {"snapshots_count": 0, "total_size": 0}
    if snapshots:
        ids = sorted(snapshots)
        raw = read("stats", "--mode", "raw-data", "--", *ids)
        logical = read("stats", "--mode", "restore-size", "--", *ids)
    for stats in (raw, logical):
        if not isinstance(stats, dict) or _stat_value(stats, "snapshots_count", required=True) != count:
            raise CollectionError("Restic stats did not cover the selected snapshots.")
    if _repository_config(read("cat", "config")) != identity:
        raise CollectionError("Restic repository identity or format changed during collection.")

    development, configuration = [], []
    ambiguous = 0
    for ident, (host, tags, timestamp) in snapshots.items():
        if host != hostname:
            continue
        if {"development", "configuration"} <= tags:
            ambiguous += 1
        elif "development" in tags:
            development.append((timestamp, ident))
        elif "configuration" in tags:
            configuration.append((timestamp, ident))

    latest_dev_time, latest_dev_id = max(development, default=(None, None))
    latest_cfg_time, latest_cfg_id = max(configuration, default=(None, None))
    logical_bytes = _stat_value(logical, "total_size", required=True)
    stored_bytes = _stat_value(raw, "total_size", required=True)
    uncompressed = _stat_value(raw, "total_uncompressed_size") if version == 2 else None
    compression_saving = _compression_stat(raw, "compression_space_saving") if version == 2 else None
    if compression_saving is None and uncompressed and stored_bytes == uncompressed:
        # Restic omits the zero-valued saving in JSON.
        compression_saving = 0.0

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hostname": hostname,
        "repository_id": repository_id,
        "repository_format": version,
        "logical_bytes": logical_bytes,
        "stored_bytes": stored_bytes,
        "uncompressed_bytes": uncompressed,
        "compression_ratio": _compression_stat(raw, "compression_ratio") if version == 2 else None,
        "compression_saving": compression_saving,
        "overall_saving": (1 - stored_bytes / logical_bytes) * 100 if logical_bytes else None,
        "reduction_factor": logical_bytes / stored_bytes if stored_bytes else None,
        "blob_count": _stat_value(raw, "total_blob_count", default=0),
        "file_count": _stat_value(logical, "total_file_count", default=0),
        "snapshot_count": count,
        "development_count": len(development),
        "configuration_count": len(configuration),
        "other_count": count - len(development) - len(configuration),
        "ambiguous_count": ambiguous,
        "latest_development_time": latest_dev_time.isoformat() if latest_dev_time else None,
        "latest_development_id": latest_dev_id,
        "latest_configuration_time": latest_cfg_time.isoformat() if latest_cfg_time else None,
        "latest_configuration_id": latest_cfg_id,
        "collection_seconds": time.monotonic() - started,
    }


def store(metrics):
    return store_sample("repository_metrics", metrics)


def main():
    path = os.environ.get("VOX_OBSERVATORY_REPOSITORY_LOCK") or LOCK_PATH
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(fd, "rb") as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                raise CollectionError("Repository lock path must be a regular file.")
            deadline = time.monotonic() + LOCK_TIMEOUT

            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    remaining = deadline - time.monotonic()

                    if remaining <= 0:
                        raise RepositoryBusy(
                            "Local repository lock wait timed out."
                        ) from None

                    time.sleep(min(LOCK_RETRY_INTERVAL, remaining))
            initialise()
            metrics = collect()
            inserted = store(metrics)
    except RepositoryBusy as error:
        print(f"status=skipped reason={error}")
        return 75
    except CollectionError as error:
        print(f"status=failed reason={error}")
        return 1
    except SchemaError as error:
        print(f"status=failed reason={error}")
        return 1
    except (OSError, sqlite3.Error):
        print("status=failed reason=Repository lock or metrics database unavailable.")
        return 1

    if not inserted:
        print("status=skipped reason=Sample already recorded.")
        return 75

    mib = 1024 ** 2
    print("=" * 48)
    print("Vox Observatory | Repository Metrics")
    print("=" * 48)
    print(f"Host:          {metrics['hostname']}")
    print(f"Timestamp:     {metrics['timestamp']}")
    print(f"Repository snapshots: {metrics['snapshot_count']}")
    print(f"Local development:    {metrics['development_count']}")
    print(f"Local configuration:  {metrics['configuration_count']}")
    print(f"Other:                {metrics['other_count']} ({metrics['ambiguous_count']} local dual-tagged)")
    print(f"Restore size:  {metrics['logical_bytes']/mib:.2f} MiB")
    print(f"Stored blobs:  {metrics['stored_bytes']/mib:.2f} MiB")
    if metrics["overall_saving"] is not None:
        print(f"Blob saving vs restore size: {metrics['overall_saving']:.2f}%")
    if metrics["reduction_factor"] is not None:
        print(f"Restore size / stored blobs: {metrics['reduction_factor']:.2f}x")
    print(f"Blobs:         {metrics['blob_count']}")
    print(f"Restore entries: {metrics['file_count']}")
    print(f"Latest dev:    {(metrics['latest_development_id'] or 'Unavailable')[:12]}")
    print(f"Latest config: {(metrics['latest_configuration_id'] or 'Unavailable')[:12]}")
    print(f"Duration:      {metrics['collection_seconds']:.2f}s")
    print("status=success")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
