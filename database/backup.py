import os
import sqlite3
import tempfile

from pathlib import Path
from datetime import datetime, timezone

from database.engine import DATABASE_PATH


BACKUP_DIR = (
    Path.home()
    / "backup-infrastructure"
    / "state"
    / "observatory"
)

BACKUP_PATH = BACKUP_DIR / "observatory-backup.db"


def main():
    os.umask(0o077)

    BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700
    )

    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(DATABASE_PATH)

    fd, filename = tempfile.mkstemp(
        prefix="observatory-",
        suffix=".tmp",
        dir=BACKUP_DIR
    )

    os.close(fd)
    temporary = Path(filename)

    source = None
    destination = None

    try:
        source = sqlite3.connect(
            DATABASE_PATH.as_uri() + "?mode=ro",
            uri=True,
            timeout=30
        )

        destination = sqlite3.connect(
            temporary,
            timeout=30
        )

        source.backup(destination)

        destination.execute(
            "PRAGMA journal_mode=DELETE"
        )

        results = [
            row[0]
            for row in destination.execute(
                "PRAGMA integrity_check"
            )
        ]

        if results != ["ok"]:
            raise RuntimeError(
                f"Integrity check failed: {results}"
            )

        system_samples = destination.execute(
            "SELECT COUNT(*) FROM system_metrics"
        ).fetchone()[0]

        repository_samples = destination.execute(
            "SELECT COUNT(*) FROM repository_metrics"
        ).fetchone()[0]

        destination.close()
        destination = None

        source.close()
        source = None

        os.chmod(temporary, 0o600)
        os.replace(temporary, BACKUP_PATH)

        print("=" * 48)
        print("Vox Observatory | Database Backup")
        print("=" * 48)
        print(
            f"Timestamp: "
            f"{datetime.now(timezone.utc).isoformat()}"
        )
        print(f"System samples:     {system_samples}")
        print(f"Repository samples: {repository_samples}")
        print(f"Database size:      "
              f"{BACKUP_PATH.stat().st_size / 1024:.2f} KiB")
        print("Integrity check:    PASSED")
        print(f"Backup: {BACKUP_PATH}")
        print("=" * 48)

    finally:
        if destination is not None:
            destination.close()

        if source is not None:
            source.close()

        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
