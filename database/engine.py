import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "database" / "observatory.sqlite3"


def connect():
    connection = sqlite3.connect(DATABASE_PATH, timeout=15)
    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA busy_timeout=15000")

    return connection


def initialise():
    connection = connect()

    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS system_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                hostname TEXT NOT NULL,
                cpu_percent REAL NOT NULL,
                cpu_cores INTEGER NOT NULL,
                load_1 REAL NOT NULL,
                load_5 REAL NOT NULL,
                load_15 REAL NOT NULL,
                memory_total INTEGER NOT NULL,
                memory_used INTEGER NOT NULL,
                memory_percent REAL NOT NULL,
                swap_total INTEGER NOT NULL,
                swap_used INTEGER NOT NULL,
                disk_total INTEGER NOT NULL,
                disk_used INTEGER NOT NULL,
                disk_percent REAL NOT NULL,
                network_sent INTEGER NOT NULL,
                network_received INTEGER NOT NULL,
                uptime_seconds INTEGER NOT NULL,
                boot_time INTEGER NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_system_timestamp
                ON system_metrics(timestamp);

            CREATE INDEX IF NOT EXISTS idx_system_host_timestamp
                ON system_metrics(hostname, timestamp);
        """)

        connection.commit()

    finally:
        connection.close()


if __name__ == "__main__":
    initialise()
    print(f"Database initialised: {DATABASE_PATH}")
