"""Reproducible single-process timings and index plans for a synthetic fixture."""

from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
from pathlib import Path
import platform
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from threading import Barrier, Event, local
from time import perf_counter
from unittest.mock import patch

from database import engine as database_engine
from fixtures.synthetic import BASE, HOST, REPO, new_database, populate, stamp
from vox_observatory_web.query import CapacityUnavailable, QueryEngine, QueryTimeout
from vox_observatory_web.query.engine import _select_sql


DAYS = 90
END = DAYS * 86400


def report(name, query):
    query()  # Warm-up, excluded from timings.
    timings = []
    for _ in range(9):
        started = perf_counter()
        result = query()
        timings.append((perf_counter() - started) * 1000)
    size = len(json.dumps(result.data, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))
    print(f"{name}: median {median(timings):.2f} ms, max {max(timings):.2f} ms (9 timed runs), "
          f"data {size:,} bytes")
    return result


def timed_outcome(operation):
    started = perf_counter()
    try:
        operation()
    except CapacityUnavailable:
        outcome = "admission rejected"
    except QueryTimeout:
        outcome = "deadline expired"
    else:
        outcome = "completed"
    return outcome, round((perf_counter() - started) * 1000, 2)


def report_workloads(query, wide_system):
    thread = local()
    check_fixture = query._check_fixture

    def signal_admission():
        if hasattr(thread, "admitted"):
            thread.admitted.set()
        check_fixture()

    def wide(admitted, barrier=None, started=None):
        thread.admitted = admitted
        if barrier is not None:
            barrier.wait(timeout=3)
        if started is not None:
            started.set()
        return timed_outcome(wide_system)

    def overview():
        return timed_outcome(lambda: query.overview(HOST, repository=REPO))

    with patch.object(query, "_check_fixture", side_effect=signal_admission):
        with ThreadPoolExecutor(2) as pool:
            barrier = Barrier(2)
            futures = [pool.submit(wide, Event(), barrier) for _ in range(2)]
            print("Concurrent 90d system pair (outcome, ms):", [task.result() for task in futures])
        for count in (1, 2):
            with ThreadPoolExecutor(count) as pool:
                first_admitted = Event()
                futures = [pool.submit(wide, first_admitted)]
                if not first_admitted.wait(timeout=2):
                    raise RuntimeError("The first wide request did not reach the reader.")
                if count == 2:
                    second_admitted, second_started = Event(), Event()
                    futures.append(pool.submit(wide, second_admitted, started=second_started))
                    if not second_started.wait(timeout=2):
                        raise RuntimeError("The second wide request did not start.")
                    # Start the overview while the second query is running or awaiting admission.
                    second_admitted.wait(timeout=0.025)
                ordinary = overview()
                print(f"Mixed workload with {count} wide request(s) (outcome, ms):",
                      "overview", ordinary, "wide", [task.result() for task in futures])


def main():
    with TemporaryDirectory(prefix="vox-query-benchmark-") as directory:
        root = Path(directory)
        path = new_database(root)
        populate(path, days=DAYS)
        query = QueryEngine(root, path.name, clock=lambda: BASE + timedelta(seconds=END))
        with closing(database_engine.connect(path, read_only=True)) as connection:
            rows = tuple(connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                         for table in database_engine.TABLES)
            print(f"CPython {platform.python_version()}, SQLite {sqlite3.sqlite_version}, Linux {platform.machine()}")
            print(f"Fixture: {DAYS} days, {rows[0]} system rows, {rows[1]} repository rows (two IDs), "
                  f"{path.stat().st_size:,} database bytes")
            for name, statement, args in (
                ("System range", _select_sql("system", ("cpu_percent",)), (HOST, stamp(0), stamp(END), 30_001)),
                ("Repository range", _select_sql("repository", ("stored_bytes",)),
                 (HOST, REPO, stamp(0), stamp(END), 30_001)),
                ("System overview", _select_sql("system", ("cpu_percent",), latest=True),
                 (HOST, stamp(END), 30_001)),
            ):
                for row in connection.execute("EXPLAIN QUERY PLAN " + statement, args):
                    print(f"{name} plan: {row['detail']}")
        report("Overview, system plus repository", lambda: query.overview(HOST, repository=REPO))
        report("System 24h raw, CPU and two network rates", lambda: query.system_series(
            HOST, start=stamp(END - 86400), end=stamp(END),
            metrics=("cpu_percent", "network_sent_rate", "network_received_rate"), resolution="raw",
        ))
        def wide_system(days=90):
            return query.system_series(
                HOST, start=stamp(END - days * 86400), end=stamp(END),
                metrics=("cpu_percent", "cpu_cores", "load_1", "load_5", "load_15", "memory_used",
                         "memory_percent", "disk_used", "disk_percent", "uptime_seconds",
                         "network_sent_rate", "network_received_rate"), resolution="auto",
            )

        report("System 30d auto, 12 metrics", lambda: wide_system(30))
        report("System 90d auto, 12 metrics", wide_system)
        report("Repository 90d auto, six metrics", lambda: query.repository_series(
            HOST, REPO, start=stamp(0), end=stamp(END),
            metrics=("logical_bytes", "stored_bytes", "overall_saving", "snapshot_count",
                     "development_count", "collection_seconds"), resolution="auto",
        ))
        report_workloads(query, wide_system)


if __name__ == "__main__":
    main()
