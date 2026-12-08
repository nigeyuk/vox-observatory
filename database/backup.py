from contextlib import closing
import fcntl
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from database.engine import SCHEMA_VERSION, TABLES, connect, database_path
from runtime_files import PublicationDurabilityError, private_directory, private_file, publish_file


BACKUP_DIR = Path.home() / "backup-infrastructure" / "state" / "observatory"
BACKUP_PATH = BACKUP_DIR / "observatory-backup.db"
COPY_TIMEOUT = 120


class BackupError(RuntimeError):
    pass


class BackupBusy(BackupError):
    pass


def _validate_copy(destination):
    if destination.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
        raise BackupError("Recovery copy could not enter standalone journal mode.")
    if [tuple(row) for row in destination.execute("PRAGMA integrity_check")] != [("ok",)]:
        raise BackupError("Recovery copy failed SQLite integrity verification.")
    version = destination.execute("PRAGMA user_version").fetchone()[0]
    tables = {row[0] for row in destination.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    metrics_tables = TABLES.keys() & tables
    if (version == SCHEMA_VERSION and metrics_tables != TABLES.keys()) or (
        version == 0 and not metrics_tables
    ) or version not in {0, SCHEMA_VERSION}:
        raise BackupError("Source does not have a supported Observatory schema.")
    return {
        table: destination.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] if table in tables else None
        for table in TABLES
    }


def _stage_copy(source_path, temporary, *, copy_timeout):
    deadline = time.monotonic() + copy_timeout

    def progress(_status, _remaining, _total):
        if time.monotonic() >= deadline:
            raise BackupError("SQLite backup copy exceeded its time budget.")

    with closing(connect(source_path, read_only=True, timeout=min(copy_timeout, 5))) as source:
        with closing(sqlite3.connect(temporary)) as destination:
            source.backup(destination, pages=128, progress=progress, sleep=0.05)
            return _validate_copy(destination)


def backup_database(source_path, target, *, copy_timeout=COPY_TIMEOUT):
    source_path = database_path(source_path)
    target = Path(target).expanduser().absolute()
    protected = [source_path.with_name(source_path.name + suffix) for suffix in ("", "-wal", "-shm", "-journal")]
    if target.resolve() in {path.resolve() for path in protected}:
        raise BackupError("Recovery copy destination must differ from the source and its sidecars.")
    private_directory(target.parent, create=True)
    lock_path = target.with_name(target.name + ".lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY, 0o600)
    with os.fdopen(fd, "rb") as lock:
        private_file(lock_path)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BackupBusy("Recovery copy publisher is already running.") from None
        return _publish_recovery_copy(source_path, target, protected, copy_timeout)


def _publish_recovery_copy(source_path, target, protected, copy_timeout):
    try:
        private_file(target)
    except FileNotFoundError:
        pass
    else:
        if any(path.exists() and path.samefile(target) for path in protected):
            raise BackupError("Recovery copy destination must differ from the source and its sidecars.")
    fd, filename = tempfile.mkstemp(prefix="observatory-", suffix=".tmp", dir=target.parent)
    os.close(fd)
    temporary = Path(filename)
    try:
        counts = _stage_copy(source_path, temporary, copy_timeout=copy_timeout)
        publish_file(temporary, target)
        return counts
    finally:
        temporary.unlink(missing_ok=True)


def main():
    target = os.environ.get("VOX_OBSERVATORY_BACKUP") or BACKUP_PATH
    try:
        counts = backup_database(database_path(), target)
    except BackupBusy as error:
        print(f"status=skipped reason={error}")
        return 75
    except PublicationDurabilityError as error:
        print(f"status=failed reason={error}")
        return 1
    except BackupError as error:
        print(f"status=failed reason={error}")
        return 1
    except (OSError, sqlite3.Error):
        print("status=failed reason=SQLite recovery copy could not be prepared or published.")
        return 1
    print("Vox Observatory | Database Backup")
    for table, count in counts.items():
        print(f"{table}: {count if count is not None else 'Unavailable (legacy table absent)'}")
    print("Integrity check: PASSED")
    print("status=success")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
