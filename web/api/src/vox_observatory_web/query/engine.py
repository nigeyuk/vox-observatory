"""Read-only, deadline-bound queries over an operator-selected synthetic fixture."""

from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from os import geteuid
from pathlib import Path
import re
import sqlite3
import stat
from threading import BoundedSemaphore
from time import monotonic, sleep

from .model import (
    CADENCE, MAX_TIME, METRICS, MIN_TIME, RATE_COUNTERS, REPOSITORY, RESOLUTIONS, SCOPE_KEYS, SYSTEM,
    CapacityUnavailable, InvalidQuery, Limits, QueryLimit, QueryTimeout, SourceUnavailable,
    epoch_seconds, gap_threshold, utc_text,
)
from .series import Observation, build_series, latest_values, normalize_value


NO_REPOSITORY = object()
TABLES = {SYSTEM: "system_metrics", REPOSITORY: "repository_metrics"}
INDEXES = {SYSTEM: "idx_system_host_timestamp", REPOSITORY: "idx_repository_timestamp"}
IDENTITY_COLUMNS = {SYSTEM: "hostname, timestamp", REPOSITORY: "hostname, timestamp, coalesce(repository_id, '')"}
REPOSITORY_ID = re.compile(r"[0-9a-f]{64}")
PROCESS_READERS = BoundedSemaphore(Limits().readers)
EXPENSIVE_HISTORY = BoundedSemaphore(1)
DAY = 86400
EXPENSIVE_WORK_MIN = 60_000
# Smaller than SQLite's default length limit, while allowing schema inspection and
# all expected values. An oversized SQL value can fail the source read.
SQLITE_VALUE_BYTES = 1024 * 1024


def _source_keys(keys):
    source = set(keys) - RATE_COUNTERS.keys()
    source.update(RATE_COUNTERS[key] for key in keys if key in RATE_COUNTERS)
    if any(key in RATE_COUNTERS for key in keys):
        source.add("boot_time")
    return tuple(sorted(source))


def _expensive_history(scope, padded_seconds, keys, columns):
    cadence = CADENCE[scope]
    estimated_rows = (padded_seconds + cadence - 1) // cadence + 1
    rate_count = sum(key in RATE_COUNTERS for key in keys)
    return estimated_rows * (len(columns) + len(keys) + 2 * rate_count) >= EXPENSIVE_WORK_MIN


def _trusted_host(host):
    if not isinstance(host, str) or not 1 <= len(host) <= 255 or "\x00" in host:
        raise InvalidQuery("Invalid configured observer.")
    try:
        if len(host.encode("utf-8")) <= 255:
            return host
    except UnicodeEncodeError:
        pass
    raise InvalidQuery("Invalid configured observer.")


def _trusted_repository(repository):
    if repository is not None and (not isinstance(repository, str) or not REPOSITORY_ID.fullmatch(repository)):
        raise InvalidQuery("Invalid configured repository.")
    return repository


def _timestamp(value):
    try:
        return epoch_seconds(value)
    except (ValueError, OverflowError):
        raise InvalidQuery("Expected a whole-second timestamp with an explicit offset.") from None


def _lexical_floor(seconds):
    # All accepted source spellings start with this fixed-width local date/time.
    return utc_text(seconds)[:-1] if seconds >= MIN_TIME else ""


def _lexical_ceiling(seconds):
    return utc_text(seconds)[:-1] if seconds <= MAX_TIME else "\uffff"


def _select_sql(scope, columns, *, latest=False):
    if scope not in TABLES or set(columns) - set(_source_keys(SCOPE_KEYS[scope])):
        raise InvalidQuery("Invalid source projection.")
    projections = [_bounded_text("timestamp"), _bounded_number("sample_version")]
    for column in columns:
        project = (_bounded_text if column != "boot_time" and METRICS[column].encoding == "utc_timestamp"
                   else _bounded_number)
        projections.append(project(column))
    repository_filter = " AND repository_id COLLATE BINARY IS ?" if scope == REPOSITORY else ""
    lower_bound = "" if latest else " AND timestamp COLLATE BINARY >= ?"
    direction = "DESC" if latest else "ASC"
    return (
        f"SELECT id, {', '.join(projections)} FROM {TABLES[scope]} "
        f"WHERE hostname COLLATE BINARY = ?{repository_filter}{lower_bound} AND timestamp COLLATE BINARY < ? "
        f"ORDER BY {TABLES[scope]}.timestamp COLLATE BINARY {direction}, id {direction} LIMIT ?"
    )


def _bounded_text(column):
    return (f"CASE WHEN {column} IS NULL OR (typeof({column}) = 'text' "
            f"AND length(CAST({column} AS BLOB)) <= 35) "
            f"THEN CAST({column} AS BLOB) ELSE X'' END AS {column}")


def _bounded_number(column):
    return (f"CASE WHEN typeof({column}) IN ('null', 'integer', 'real') "
            f"THEN {column} ELSE '' END AS {column}")


@dataclass(frozen=True, slots=True)
class Result:
    data: dict
    diagnostics: dict[str, int]
    as_of: str


class _Budget:
    def __init__(self, limits):
        self.limits = limits
        started = monotonic()
        self.end = started + limits.deadline_ms / 1000
        self.admit_by = min(self.end, started + limits.admission_ms / 1000)
        self.rows_left = limits.rows

    def check(self):
        if monotonic() >= self.end:
            raise QueryTimeout("Query deadline exceeded.")

    def progress(self):
        return int(monotonic() >= self.end)

    @contextmanager
    def admission(self, local, *, expensive=False):
        gates = (local, PROCESS_READERS)
        if expensive:
            gates = (EXPENSIVE_HISTORY, *gates)
        acquired = []
        try:
            for gate in gates:
                self.check()
                if not gate.acquire(timeout=max(0.0, self.admit_by - monotonic())):
                    self.check()
                    raise CapacityUnavailable("Query capacity is unavailable.")
                acquired.append(gate)
                self.check()
                if self.limits.admission_ms and monotonic() >= self.admit_by:
                    raise CapacityUnavailable("Query capacity is unavailable.")
            yield
        finally:
            for gate in reversed(acquired):
                gate.release()

    def count_row(self):
        self.check()
        if not self.rows_left:
            raise QueryLimit("Candidate row limit exceeded.")
        self.rows_left -= 1


class QueryEngine:
    """Configure a fixture once and supply trusted internal selectors per query."""

    def __init__(self, fixture_root, database, *, limits=None, clock=None):
        self._root = Path(fixture_root).absolute()
        self._path = self._root / database
        if limits is None:
            limits = Limits()
        if type(limits) is not Limits:
            raise TypeError("Expected validated query limits.")
        self._limits = limits
        self._clock = clock if clock is not None else lambda: datetime.now(timezone.utc).replace(microsecond=0)
        self._readers = BoundedSemaphore(limits.readers)
        if not self._path.is_relative_to(self._root):
            raise SourceUnavailable("Invalid fixture configuration.")

    def _check_fixture(self):
        if self._root == self._path or ".." in self._path.parts or self._path.resolve() != self._path:
            raise SourceUnavailable("Invalid fixture configuration.")
        for directory in (self._root, *self._path.parent.parents, self._path.parent):
            if directory.is_relative_to(self._root):
                info = directory.lstat()
                if not stat.S_ISDIR(info.st_mode) or info.st_uid != geteuid() or info.st_mode & 0o077:
                    raise SourceUnavailable("Fixture directories must be private and owned by the reader.")
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                info = self._path.with_name(self._path.name + suffix).lstat()
            except FileNotFoundError:
                if suffix:
                    continue
                raise
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise SourceUnavailable("Fixture files must be private regular files owned by the reader.")

    @staticmethod
    def _verify_schema(connection):
        if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise SourceUnavailable("Unsupported fixture schema version.")
        if connection.execute("PRAGMA encoding").fetchone()[0] != "UTF-8":
            raise SourceUnavailable("Unsupported fixture text encoding.")
        tables = {row["name"]: row for row in connection.execute("PRAGMA main.table_list")
                  if row["type"] == "table"}
        for scope, table in TABLES.items():
            columns = {row["name"]: row for row in connection.execute(f"PRAGMA main.table_info({table})")}
            required = {"id", "timestamp", "hostname", "sample_version", *_source_keys(SCOPE_KEYS[scope])}
            if scope == REPOSITORY:
                required.add("repository_id")
            if table not in tables or not required <= columns.keys():
                raise SourceUnavailable("Fixture metric tables are incompatible.")
            indexes = {row["name"]: row for row in connection.execute(f"PRAGMA main.index_list({table})")}
            # A real INTEGER PRIMARY KEY aliases rowid and has no separate PK index.
            if (tables[table]["wr"] or columns["id"]["type"].upper() != "INTEGER" or columns["id"]["pk"] != 1
                    or sum(bool(row["pk"]) for row in columns.values()) != 1
                    or any(row["origin"] == "pk" for row in indexes.values())):
                raise SourceUnavailable("Fixture row identity is incompatible.")
            if (any(columns[key]["type"].upper() != "TEXT" or not columns[key]["notnull"]
                    for key in ("hostname", "timestamp")) or columns["sample_version"]["type"].upper() != "INTEGER"
                    or columns["sample_version"]["notnull"]
                    or (scope == REPOSITORY and (columns["repository_id"]["type"].upper() != "TEXT"
                                                 or columns["repository_id"]["notnull"]))):
                raise SourceUnavailable("Fixture sample identity columns are incompatible.")
            index = INDEXES[scope]
            definition = [(row["name"], row["coll"], row["desc"]) for row in
                          connection.execute(f"PRAGMA main.index_xinfo({index})") if row["key"]]
            if index not in indexes or indexes[index]["partial"] or definition != [
                ("hostname", "BINARY", 0), ("timestamp", "BINARY", 0)
            ]:
                raise SourceUnavailable("Fixture range index is incompatible.")
            identity = f"idx_{table}_sample_identity"
            row = connection.execute(
                "SELECT sql FROM main.sqlite_schema WHERE type='index' AND name=? AND tbl_name=?",
                (identity, table),
            ).fetchone()
            expected = f"CREATE UNIQUE INDEX {identity} ON {table} ({IDENTITY_COLUMNS[scope]}) WHERE sample_version = 1"
            if (identity not in indexes or not indexes[identity]["unique"] or not indexes[identity]["partial"]
                    or row is None or not isinstance(row["sql"], str)
                    or " ".join(row["sql"].lower().split()) != expected.lower()):
                raise SourceUnavailable("Fixture sample identity index is incompatible.")

    def _read(self, budget, operation):
        busy_end = None
        while True:
            budget.check()
            if busy_end is not None and monotonic() >= busy_end:
                raise SourceUnavailable("Fixture source is busy.")
            try:
                self._check_fixture()
                budget.check()
                # Busy waits are handled here so retries share one monotonic budget.
                with closing(sqlite3.connect(self._path.as_uri() + "?mode=ro", uri=True, timeout=0)) as connection:
                    connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, SQLITE_VALUE_BYTES)
                    connection.row_factory = sqlite3.Row
                    connection.set_progress_handler(budget.progress, 1000)
                    connection.execute("PRAGMA query_only=ON")
                    connection.execute("PRAGMA trusted_schema=OFF")
                    connection.execute("BEGIN")
                    self._verify_schema(connection)
                    # A retry discards partial data and diagnostics, while retaining the row charge.
                    diagnostics = Counter()
                    data = operation(connection, diagnostics)
                budget.check()
                return data, diagnostics
            except OSError:
                raise SourceUnavailable("Fixture source is unavailable.") from None
            except sqlite3.Error as error:
                budget.check()
                code = getattr(error, "sqlite_errorcode", 0) & 0xff
                if code == sqlite3.SQLITE_INTERRUPT:
                    raise QueryTimeout("Query deadline exceeded.") from None
                if code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise SourceUnavailable("Fixture read failed.") from None
                now = monotonic()
                if busy_end is None:
                    busy_end = min(budget.end, now + self._limits.busy_ms / 1000)
                if now >= busy_end:
                    raise SourceUnavailable("Fixture source is busy.") from None
                sleep(min(0.005, busy_end - now))

    def _finish(self, budget, data, diagnostics, now):
        # Structural point, gap, and metric limits bound the temporary encoding.
        # ASCII JSON has exactly one UTF-8 byte per character.
        budget.check()
        size = len(json.dumps(data, separators=(",", ":"), ensure_ascii=True, allow_nan=False))
        budget.check()
        if size > self._limits.result_bytes:
            raise QueryLimit("Materialized result size limit exceeded.")
        return Result(data, dict(diagnostics), utc_text(now))

    def _rows(self, connection, budget, scope, columns, host, repository, lower, upper):
        latest = lower is None
        parameters = [host]
        if scope == REPOSITORY:
            parameters.append(repository)
        if not latest:
            parameters.append(_lexical_floor(lower))
        parameters.extend((_lexical_ceiling(upper), budget.rows_left + 1))
        return connection.execute(_select_sql(scope, columns, latest=latest), parameters)

    @staticmethod
    def _candidate(row, diagnostics):
        value = row["timestamp"]
        try:
            if not isinstance(value, bytes):
                raise ValueError
            instant = epoch_seconds(value.decode("utf-8"))
        except (ValueError, OverflowError):
            diagnostics["invalid_timestamp"] += 1
            return None
        version = row["sample_version"]
        if version is not None and (type(version) is not int or version != 1):
            diagnostics["invalid_sample_version"] += 1
            return None
        ident = row["id"]
        if type(ident) is not int or not -(2**63) <= ident < 2**63:
            diagnostics["invalid_row_id"] += 1
            return None
        return instant, int(version == 1), ident

    @staticmethod
    def _observations(candidates, columns, diagnostics, budget):
        result = []
        for instant, (_, row) in sorted(candidates.items()):
            budget.check()
            result.append(Observation(instant, {
                key: normalize_value(key, row[key], diagnostics) for key in columns
            }))
        budget.check()
        return result

    def _latest(self, connection, budget, diagnostics, scope, host, repository, now):
        keys = SCOPE_KEYS[scope]
        columns = _source_keys(keys)
        count_needed = 2 if scope == SYSTEM else 1
        candidates = {}
        cutoff = b""
        for row in self._rows(connection, budget, scope, columns, host, repository, None, now + DAY):
            budget.count_row()
            if row["timestamp"] and row["timestamp"] < cutoff:
                break
            candidate = self._candidate(row, diagnostics)
            if candidate is not None:
                instant, version, ident = candidate
                if instant <= now:
                    self._prefer(candidates, instant, (version, ident), row, diagnostics)
                    if len(candidates) > count_needed:
                        del candidates[min(candidates)]
                    if len(candidates) == count_needed:
                        cutoff = _lexical_floor(min(candidates) - DAY).encode("ascii")
        rows = self._observations(candidates, columns, diagnostics, budget)
        freshness = "missing"
        sample = None
        if rows:
            freshness = "stale" if now - rows[-1].time > gap_threshold(scope) else "current"
            sample = {"observed_at": utc_text(rows[-1].time), "values": latest_values(rows, keys)}
        return {"freshness": freshness, "expected_interval_seconds": CADENCE[scope],
                "stale_after_seconds": gap_threshold(scope), "sample": sample}

    @staticmethod
    def _prefer(candidates, instant, rank, row, diagnostics):
        existing = candidates.get(instant)
        if existing is not None:
            diagnostics["duplicate_observation"] += 1
        if existing is None or rank > existing[0]:
            candidates[instant] = rank, row

    def overview(self, host, *, repository=NO_REPOSITORY):
        """Return both streams from one snapshot. Use None for explicit legacy history."""
        budget = _Budget(self._limits)
        _trusted_host(host)
        if repository is not NO_REPOSITORY:
            _trusted_repository(repository)
        now = _timestamp(self._clock())

        def read(connection, diagnostics):
            system = self._latest(connection, budget, diagnostics, SYSTEM, host, None, now)
            repo = None if repository is NO_REPOSITORY else self._latest(
                connection, budget, diagnostics, REPOSITORY, host, repository, now,
            )
            return {"system": system, "repository": repo}

        with budget.admission(self._readers):
            data, diagnostics = self._read(budget, read)
            return self._finish(budget, data, diagnostics, now)

    def readiness(self):
        """Check the configured fixture and schema within the query budgets."""
        budget = _Budget(self._limits)
        with budget.admission(self._readers):
            self._read(budget, lambda _connection, _diagnostics: None)

    def system_series(self, host, *, start, end, metrics, resolution):
        return self._series(SYSTEM, host, None, start, end, metrics, resolution)

    def repository_series(self, host, repository, *, start, end, metrics, resolution):
        """Read one observer's repository, with None selecting only unidentified rows."""
        return self._series(REPOSITORY, host, repository, start, end, metrics, resolution)

    def _series(self, scope, host, repository, start, end, metrics, resolution):
        budget = _Budget(self._limits)
        _trusted_host(host)
        _trusted_repository(repository)
        start, end = _timestamp(start), _timestamp(end)
        now = _timestamp(self._clock())
        if not start < end <= now:
            raise InvalidQuery("Invalid series time range.")
        if end - start > self._limits.range_seconds:
            raise QueryLimit("Series range limit exceeded.")
        if not isinstance(metrics, (tuple, list)) or not metrics:
            raise InvalidQuery("Provide one or more metric keys.")
        if len(metrics) > self._limits.metrics:
            raise QueryLimit("Metric limit exceeded.")
        keys = tuple(metrics)
        if (any(not isinstance(key, str) or key not in SCOPE_KEYS[scope] or not METRICS[key].series
                for key in keys) or len(set(keys)) != len(keys)):
            raise InvalidQuery("Invalid, duplicate, or out-of-scope metric.")
        bucket = self._resolution(scope, resolution, start, end)
        columns = _source_keys(keys)
        needs_rate = any(key in RATE_COUNTERS for key in keys)
        earliest = start - gap_threshold(SYSTEM) if needs_rate else start
        include_right = bool(bucket and needs_rate)
        expensive = _expensive_history(scope, end - earliest + 2 * DAY, keys, columns)

        def read(connection, diagnostics):
            candidates = {}
            before = None
            for row in self._rows(connection, budget, scope, columns, host, repository,
                                  earliest - DAY, end + DAY):
                budget.count_row()
                candidate = self._candidate(row, diagnostics)
                if candidate is None:
                    continue
                instant, version, ident = candidate
                if earliest <= instant < start:
                    rank = (instant, version, ident)
                    if before is None or rank > before[0]:
                        before = rank, row
                elif start <= instant < end or (include_right and instant == end):
                    self._prefer(candidates, instant, (version, ident), row, diagnostics)
            if before is not None:
                rank, row = before
                candidates[rank[0]] = rank[1:], row
            return self._observations(candidates, columns, diagnostics, budget)

        with budget.admission(self._readers, expensive=expensive):
            rows, diagnostics = self._read(budget, read)
            data = build_series(rows, keys, start, end, bucket, self._limits.points, budget.check)
            return self._finish(budget, data, diagnostics, now)

    def _resolution(self, scope, resolution, start, end):
        if resolution == "raw":
            return None
        if not isinstance(resolution, str) or (resolution != "auto" and resolution not in RESOLUTIONS):
            raise InvalidQuery("Unknown series resolution.")
        possible = RESOLUTIONS.values() if resolution == "auto" else (RESOLUTIONS[resolution],)
        for width in possible:
            if width < CADENCE[scope]:
                if resolution != "auto":
                    raise InvalidQuery("Resolution is shorter than the collection cadence.")
                continue
            count = (end - 1) // width - start // width + 1
            if count <= self._limits.points:
                return width
        raise QueryLimit("No permitted resolution fits the point limit.")
