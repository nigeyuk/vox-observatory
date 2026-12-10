"""Disposable schema-v1 fixtures built with Observatory's existing schema code."""

from contextlib import closing
from datetime import datetime, timedelta, timezone

from database import engine


BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)
HOST = "synthetic-observer"
REPO = "a" * 64
OTHER_REPO = "b" * 64


def stamp(seconds):
    return (BASE + timedelta(seconds=seconds)).isoformat(timespec="seconds")


def new_database(root):
    path = root / "fixture.sqlite3"
    engine.initialise(path)
    return path


def insert(connection, table, seconds, *, hostname=HOST, version=1, **values):
    fields = engine.TABLES[table]
    row = {key: 1 for key, definition in fields.items() if "NOT NULL" in definition}
    row.update(timestamp=stamp(seconds), hostname=hostname,
               sample_version=version)
    if table == "repository_metrics" and version == 1:
        row["repository_id"] = REPO
    row.update(values)
    placeholders = ", ".join(f":{key}" for key in row)
    connection.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({placeholders})", row)


def populate(path, *, days):
    with closing(engine.connect(path)) as connection, connection:
        for sample in range(days * 288):
            insert(connection, "system_metrics", sample * 300, cpu_percent=sample % 100,
                   network_sent=sample * 1_000_000, network_received=sample * 2_000_000,
                   boot_time=1_767_225_600)
        for sample in range(days * 24):
            for repository in (REPO, OTHER_REPO):
                insert(connection, "repository_metrics", sample * 3600, repository_id=repository,
                       logical_bytes=2**53 + sample, stored_bytes=sample, repository_format=2)
