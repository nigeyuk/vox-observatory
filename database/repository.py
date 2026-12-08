from database.engine import connect


def initialise():
    connection = connect()

    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS repository_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                hostname TEXT NOT NULL,
                logical_bytes INTEGER NOT NULL,
                stored_bytes INTEGER NOT NULL,
                uncompressed_bytes INTEGER NOT NULL,
                compression_ratio REAL,
                compression_saving REAL,
                overall_saving REAL,
                reduction_factor REAL,
                blob_count INTEGER NOT NULL,
                file_count INTEGER NOT NULL,
                snapshot_count INTEGER NOT NULL,
                development_count INTEGER NOT NULL,
                configuration_count INTEGER NOT NULL,
                other_count INTEGER NOT NULL,
                latest_development_time TEXT,
                latest_development_id TEXT,
                latest_configuration_time TEXT,
                latest_configuration_id TEXT,
                collection_seconds REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_repository_timestamp
                ON repository_metrics(hostname, timestamp);
        """)

        connection.commit()

    finally:
        connection.close()
