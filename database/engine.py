import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3

from runtime_files import private_directory, private_file


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "database" / "observatory.sqlite3"
SCHEMA_VERSION = 1

SYSTEM_FIELDS = {
    "timestamp": "TEXT NOT NULL",
    "hostname": "TEXT NOT NULL",
    "cpu_percent": "REAL NOT NULL",
    "cpu_cores": "INTEGER",
    "load_1": "REAL NOT NULL",
    "load_5": "REAL NOT NULL",
    "load_15": "REAL NOT NULL",
    "memory_total": "INTEGER NOT NULL",
    "memory_used": "INTEGER NOT NULL",
    "memory_percent": "REAL NOT NULL",
    "swap_total": "INTEGER NOT NULL",
    "swap_used": "INTEGER NOT NULL",
    "disk_total": "INTEGER NOT NULL",
    "disk_used": "INTEGER NOT NULL",
    "disk_percent": "REAL NOT NULL",
    "network_sent": "INTEGER",
    "network_received": "INTEGER",
    "uptime_seconds": "INTEGER",
    "boot_time": "INTEGER NOT NULL",
}

REPOSITORY_FIELDS = {
    "timestamp": "TEXT NOT NULL",
    "hostname": "TEXT NOT NULL",
    "logical_bytes": "INTEGER NOT NULL",
    "stored_bytes": "INTEGER NOT NULL",
    "uncompressed_bytes": "INTEGER",
    "compression_ratio": "REAL",
    "compression_saving": "REAL",
    "overall_saving": "REAL",
    "reduction_factor": "REAL",
    "blob_count": "INTEGER NOT NULL",
    "file_count": "INTEGER NOT NULL",
    "snapshot_count": "INTEGER NOT NULL",
    "development_count": "INTEGER NOT NULL",
    "configuration_count": "INTEGER NOT NULL",
    "other_count": "INTEGER NOT NULL",
    "latest_development_time": "TEXT",
    "latest_development_id": "TEXT",
    "latest_configuration_time": "TEXT",
    "latest_configuration_id": "TEXT",
    "collection_seconds": "REAL NOT NULL",
    "repository_id": "TEXT",
    "repository_format": "INTEGER",
    "ambiguous_count": "INTEGER",
}

TABLES = {
    "system_metrics": SYSTEM_FIELDS,
    "repository_metrics": REPOSITORY_FIELDS,
}
IDENTITY_COLUMNS = {
    "system_metrics": "hostname, timestamp",
    "repository_metrics": "hostname, timestamp, coalesce(repository_id, '')",
}
INDEXES = {
    "system_metrics": {
        "idx_system_timestamp": "timestamp",
        "idx_system_host_timestamp": "hostname, timestamp",
    },
    "repository_metrics": {
        "idx_repository_timestamp": "hostname, timestamp",
    },
}
NEW_REPOSITORY_FIELDS = {"repository_id", "repository_format", "ambiguous_count"}


class SchemaError(RuntimeError):
    pass


def database_path(path=None):
    if path is None:
        path = os.environ.get("VOX_OBSERVATORY_DATABASE") or DATABASE_PATH
    return Path(path).expanduser().absolute()


def connect(path=None, *, read_only=False, create=False, timeout=15):
    path = database_path(path)
    private_directory(path.parent, create=create)
    if create:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
    private_file(path)
    for suffix in ("-wal", "-shm", "-journal"):
        try:
            private_file(path.with_name(path.name + suffix))
        except FileNotFoundError:
            pass

    mode = "ro" if read_only else "rw"
    connection = sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True, timeout=timeout)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection
    except BaseException:
        connection.close()
        raise


def _create_table(connection, table, fields):
    columns = ", ".join(f"{name} {definition}" for name, definition in fields.items())
    connection.execute(f"""
        CREATE TABLE {table} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            {columns},
            sample_version INTEGER CHECK (sample_version IS NULL OR sample_version = 1)
        )
    """)


def _migrate_table(connection, table, fields):
    legacy_fields = [name for name in fields if name not in NEW_REPOSITORY_FIELDS]
    column_names = ["id", *legacy_fields]
    actual = connection.execute(f"PRAGMA table_info({table})").fetchall()
    if [row["name"] for row in actual] != column_names:
        raise SchemaError(f"Unexpected legacy columns in {table}. Inspect an isolated copy before migration.")
    objects = connection.execute(
        "SELECT type, name FROM sqlite_schema WHERE tbl_name = ? AND type IN ('index', 'trigger')",
        (table,),
    )
    if any(row["type"] != "index" or row["name"] not in INDEXES[table] for row in objects):
        raise SchemaError(f"Unexpected legacy indexes or triggers on {table}.")
    sequence = connection.execute("SELECT seq FROM sqlite_sequence WHERE name = ?", (table,)).fetchone()
    staging = f"{table}_v1"
    _create_table(connection, staging, fields)
    columns = ", ".join(column_names)
    connection.execute(f"INSERT INTO {staging} ({columns}) SELECT {columns} FROM {table}")
    connection.execute(f"DROP TABLE {table}")
    connection.execute(f"ALTER TABLE {staging} RENAME TO {table}")
    if sequence is not None:
        connection.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
        connection.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (table, sequence["seq"]))


def _schema_version(connection):
    return connection.execute("PRAGMA user_version").fetchone()[0]


def _enable_wal(connection):
    if connection.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
        mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        if mode != "wal":
            raise SchemaError("Database filesystem does not support WAL mode.")


def _initialise(path, *, allow_migration):
    with closing(connect(path, create=not allow_migration)) as connection:
        if _schema_version(connection) == SCHEMA_VERSION:
            _enable_wal(connection)
            return
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            version = _schema_version(connection)
            if version == SCHEMA_VERSION:
                # Another process completed bootstrap while this connection waited.
                pass
            elif version == 0:
                _upgrade_baseline(connection, allow_migration)
            else:
                raise SchemaError(f"Unsupported database schema version {version}.")
        _enable_wal(connection)


def _upgrade_baseline(connection, allow_migration):
    objects = connection.execute("""
        SELECT type, name FROM sqlite_schema
        WHERE name NOT LIKE 'sqlite_%' AND type IN ('table', 'view')
    """)
    existing = set()
    for row in objects:
        if row["type"] != "table" or row["name"] not in TABLES:
            raise SchemaError("Database contains unexpected objects.")
        existing.add(row["name"])
    if existing and not allow_migration:
        raise SchemaError("Baseline database requires explicit migration of an approved database path.")
    for table, fields in TABLES.items():
        if table in existing:
            _migrate_table(connection, table, fields)
        else:
            _create_table(connection, table, fields)
        for index, columns in INDEXES[table].items():
            connection.execute(f"CREATE INDEX {index} ON {table} ({columns})")
        connection.execute(f"""
            CREATE UNIQUE INDEX idx_{table}_sample_identity
            ON {table} ({IDENTITY_COLUMNS[table]}) WHERE sample_version = 1
        """)
    connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


def initialise(path=None):
    _initialise(path, allow_migration=False)


def migrate(path):
    _initialise(path, allow_migration=True)


def store_sample(table, metrics, *, path=None):
    fields = TABLES[table]
    required = {name for name, definition in fields.items() if "NOT NULL" in definition}
    if not required <= metrics.keys() <= fields.keys():
        raise ValueError(f"Unexpected fields for {table}.")
    names = [name for name in fields if name in metrics]
    columns = ", ".join(names)
    parameters = ", ".join(f":{name}" for name in names)
    with closing(connect(path)) as connection, connection:
        if _schema_version(connection) != SCHEMA_VERSION:
            raise SchemaError("Database must be initialised before storing samples.")
        result = connection.execute(f"""
            INSERT INTO {table} ({columns}, sample_version)
            VALUES ({parameters}, 1)
            ON CONFLICT ({IDENTITY_COLUMNS[table]}) WHERE sample_version = 1 DO NOTHING
        """, metrics)
        return result.rowcount == 1


def main():
    parser = argparse.ArgumentParser(description="Initialise or explicitly migrate an Observatory database.")
    parser.add_argument("--database", type=Path, help="Path to the database")
    parser.add_argument("--migrate", action="store_true", help="Migrate the explicitly named existing database")
    args = parser.parse_args()
    if args.migrate:
        if args.database is None:
            parser.error("--migrate requires --database")
        migrate(args.database)
    else:
        initialise(args.database)
    print(f"Observatory database schema {SCHEMA_VERSION} ready.")


if __name__ == "__main__":
    main()
