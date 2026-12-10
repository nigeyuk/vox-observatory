"""Metric metadata, request limits, and sanitized query failures."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re


class QueryError(RuntimeError):
    """Base class for errors safe to map to a public API response."""


class InvalidQuery(QueryError):
    pass


class QueryLimit(QueryError):
    pass


class SourceUnavailable(QueryError):
    pass


class QueryTimeout(QueryError):
    pass


class CapacityUnavailable(QueryError):
    pass


@dataclass(frozen=True, slots=True)
class Limits:
    range_seconds: int = 90 * 86400
    rows: int = 30_000
    points: int = 1_000
    metrics: int = 12
    result_bytes: int = 2 * 1024 * 1024
    deadline_ms: int = 1_000
    busy_ms: int = 250
    admission_ms: int = 100
    readers: int = 2

    def __post_init__(self):
        for name, maximum in self.__dataclass_fields__.items():
            value = getattr(self, name)
            minimum = 0 if name in {"busy_ms", "admission_ms"} else 1
            if type(value) is not int or not minimum <= value <= maximum.default:
                raise ValueError(f"Invalid query limit: {name}.")


SYSTEM = "system"
REPOSITORY = "repository"
CADENCE = {SYSTEM: 300, REPOSITORY: 3600}
RESOLUTIONS = {"5m": 300, "15m": 900, "1h": 3600, "6h": 21600, "1d": 86400}
RATE_COUNTERS = {"network_sent_rate": "network_sent", "network_received_rate": "network_received"}
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MIN_TIME = (datetime.min.replace(tzinfo=timezone.utc) - EPOCH).days * 86400
MAX_TIME = (datetime.max.replace(tzinfo=timezone.utc) - EPOCH).days * 86400 + 86399
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                       r"(?:\.[0-9]{1,9})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])")


def epoch_seconds(value, *, allow_fraction=False):
    if isinstance(value, str):
        if len(value) > 35 or not TIMESTAMP.fullmatch(value):
            raise ValueError("Invalid timestamp.")
        if not allow_fraction and "." in value:
            raise ValueError("Expected whole-second timestamp.")
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Expected a timestamp with an explicit offset.")
    delta = value.astimezone(timezone.utc) - EPOCH
    if not allow_fraction and delta.microseconds:
        raise ValueError("Expected whole-second timestamp.")
    return delta.days * 86400 + delta.seconds


def utc_text(seconds):
    return (EPOCH + timedelta(seconds=seconds)).isoformat(timespec="seconds")[:-6] + "Z"


def gap_threshold(scope):
    return CADENCE[scope] * 3 // 2


@dataclass(frozen=True, slots=True)
class Metric:
    scope: str
    label: str
    unit: str
    encoding: str
    aggregation: str | None
    nullable: bool = False
    origin: str = "observed"

    @property
    def series(self):
        return self.aggregation is not None


def _metric_catalogue():
    system = {
        "cpu_percent": Metric(SYSTEM, "CPU utilisation", "percent", "number", "mean"),
        "cpu_cores": Metric(SYSTEM, "Logical CPU cores", "cores", "decimal_integer", "last", True),
        "load_1": Metric(SYSTEM, "One-minute load average", "load", "number", "mean"),
        "load_5": Metric(SYSTEM, "Five-minute load average", "load", "number", "mean"),
        "load_15": Metric(SYSTEM, "Fifteen-minute load average", "load", "number", "mean"),
        "memory_total": Metric(SYSTEM, "Total memory", "bytes", "decimal_integer", "last"),
        "memory_used": Metric(SYSTEM, "Used memory", "bytes", "decimal_integer", "last", origin="calculated"),
        "memory_percent": Metric(SYSTEM, "Memory utilisation", "percent", "number", "mean"),
        "swap_total": Metric(SYSTEM, "Total swap", "bytes", "decimal_integer", "last"),
        "swap_used": Metric(SYSTEM, "Used swap", "bytes", "decimal_integer", "last"),
        "disk_total": Metric(SYSTEM, "Root filesystem capacity", "bytes", "decimal_integer", "last"),
        "disk_used": Metric(SYSTEM, "Root filesystem used", "bytes", "decimal_integer", "last"),
        "disk_percent": Metric(SYSTEM, "Root filesystem utilisation", "percent", "number", "mean"),
        "network_sent": Metric(SYSTEM, "Cumulative network bytes sent", "bytes", "decimal_integer", "last", True),
        "network_received": Metric(SYSTEM, "Cumulative network bytes received", "bytes", "decimal_integer", "last", True),
        "network_sent_rate": Metric(SYSTEM, "Network send rate", "bytes_per_second", "number", "elapsed_weighted_mean", True, "calculated"),
        "network_received_rate": Metric(SYSTEM, "Network receive rate", "bytes_per_second", "number", "elapsed_weighted_mean", True, "calculated"),
        "uptime_seconds": Metric(SYSTEM, "Uptime", "seconds", "decimal_integer", "last", True),
        "boot_time": Metric(SYSTEM, "Boot time", "utc_timestamp", "utc_timestamp", None),
    }
    repository = {
        "logical_bytes": Metric(REPOSITORY, "Restore size", "bytes", "decimal_integer", "last"),
        "stored_bytes": Metric(REPOSITORY, "Raw referenced blob bytes", "bytes", "decimal_integer", "last"),
        "uncompressed_bytes": Metric(REPOSITORY, "Uncompressed blob bytes", "bytes", "decimal_integer", "last", True),
        "compression_ratio": Metric(REPOSITORY, "Restic compression ratio", "ratio", "number", "last", True),
        "compression_saving": Metric(REPOSITORY, "Restic compression saving", "percent", "number", "last", True),
        "overall_saving": Metric(REPOSITORY, "Overall saving", "percent", "number", "last", True, "calculated"),
        "reduction_factor": Metric(REPOSITORY, "Logical to stored size factor", "ratio", "number", "last", True, "calculated"),
        "blob_count": Metric(REPOSITORY, "Blob count", "count", "decimal_integer", "last"),
        "file_count": Metric(REPOSITORY, "Restore file count", "count", "decimal_integer", "last"),
        "snapshot_count": Metric(REPOSITORY, "Snapshot count", "count", "decimal_integer", "last"),
        "development_count": Metric(REPOSITORY, "Development snapshots", "count", "decimal_integer", "last", origin="calculated"),
        "configuration_count": Metric(REPOSITORY, "Configuration snapshots", "count", "decimal_integer", "last", origin="calculated"),
        "other_count": Metric(REPOSITORY, "Other snapshots", "count", "decimal_integer", "last", origin="calculated"),
        "ambiguous_count": Metric(REPOSITORY, "Ambiguous local snapshots", "count", "decimal_integer", "last", True, "calculated"),
        "collection_seconds": Metric(REPOSITORY, "Repository collection duration", "seconds", "number", "mean"),
        "repository_format": Metric(REPOSITORY, "Restic repository format", "version", "decimal_integer", None, True),
        "latest_development_time": Metric(REPOSITORY, "Latest development snapshot", "utc_timestamp", "utc_timestamp", None, True),
        "latest_configuration_time": Metric(REPOSITORY, "Latest configuration snapshot", "utc_timestamp", "utc_timestamp", None, True),
    }
    return system | repository


METRICS = _metric_catalogue()
SCOPE_KEYS = {scope: tuple(key for key, metric in METRICS.items() if metric.scope == scope) for scope in CADENCE}


def metric_catalogue(scope=None):
    if scope is not None and (not isinstance(scope, str) or scope not in CADENCE):
        raise InvalidQuery("Unknown metric scope.")
    return [
        {"key": key, "scope": metric.scope, "label": metric.label, "unit": metric.unit,
         "encoding": metric.encoding, "origin": metric.origin, "nullable": metric.nullable,
         "series": metric.series, "aggregation": metric.aggregation,
         "expected_interval_seconds": CADENCE[metric.scope]}
        for key, metric in sorted(METRICS.items()) if scope is None or metric.scope == scope
    ]
