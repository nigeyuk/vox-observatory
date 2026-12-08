"""Inspect deployment database generations without invoking collectors."""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import os
import socket
import sqlite3
import stat


METRICS = {"system_metrics": 450, "repository_metrics": 5400}


class DeploymentError(RuntimeError):
    pass


def private_file(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise DeploymentError("Expected an owned private regular file with one link.")


@contextmanager
def read_database(path):
    private_file(path)
    for suffix in ("-wal", "-shm", "-journal"):
        try:
            private_file(path.with_name(path.name + suffix))
        except FileNotFoundError:
            pass
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as connection:
        with connection:
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("BEGIN")
            yield connection


def version_and_columns(connection):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    columns = {}
    for table in METRICS.keys() & tables:
        columns[table] = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
    return version, columns


def require_integrity(connection):
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise DeploymentError("SQLite integrity check failed.")


def require_compatible(connection, release):
    version, columns = version_and_columns(connection)
    if version != release["schema"] or columns != release["columns"]:
        raise DeploymentError("Database schema is incompatible with the selected release.")
    for table, identity in release["identities"].items():
        index = f"idx_{table}_sample_identity"
        row = connection.execute(
            "SELECT sql FROM sqlite_schema WHERE type='index' AND name=? AND tbl_name=?",
            (index, table),
        ).fetchone()
        expected = f"CREATE UNIQUE INDEX {index} ON {table} ({identity}) WHERE sample_version = 1"
        if row is None or " ".join(row[0].lower().split()) != expected.lower():
            raise DeploymentError("Database is missing a compatible sample identity index.")
    return version


def _identifier(name):
    return '"' + name.replace('"', '""') + '"'


def history(connection, columns):
    digest = hashlib.sha256()
    for table, fields in sorted(columns.items()):
        digest.update(repr((table, fields)).encode() + b"\n")
        selected = ", ".join(_identifier(field) for field in fields)
        for row in connection.execute(f"SELECT {selected} FROM {table} ORDER BY id"):
            digest.update(repr(row).encode() + b"\n")
        sequence = connection.execute("SELECT seq FROM sqlite_sequence WHERE name = ?", (table,)).fetchone()
        digest.update(repr(sequence).encode() + b"\n")
    return digest.hexdigest()


def fingerprint(path):
    with read_database(path) as connection:
        require_integrity(connection)
        version, columns = version_and_columns(connection)
        if not columns:
            raise DeploymentError("Database has no Observatory metrics tables.")
        return version, columns, history(connection, columns)


def verify_health(connection, *, since, now=None, hostname=None):
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    hostname = hostname or socket.gethostname()
    results = {}
    for table, limit in METRICS.items():
        latest = connection.execute(
            f"SELECT max(timestamp) FROM {table} WHERE hostname = ? AND timestamp <= ?",
            (hostname, now.isoformat(timespec="seconds")),
        ).fetchone()[0]
        try:
            timestamp = datetime.fromisoformat(latest) if latest else None
            if timestamp is None or timestamp.tzinfo is None:
                results[table] = "unavailable"
            elif timestamp > now:
                results[table] = "unavailable"
            elif now - timestamp > timedelta(seconds=limit):
                results[table] = "stale"
            elif timestamp < since:
                results[table] = "awaiting-post-activation"
            else:
                results[table] = "current"
        except (TypeError, ValueError):
            results[table] = "unavailable"
    return results
