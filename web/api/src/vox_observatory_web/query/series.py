"""Normalize metric values and build bounded, deterministic time series."""

from dataclasses import dataclass
from math import fsum, isfinite
from statistics import mean

from .model import (
    METRICS, MIN_TIME, MAX_TIME, RATE_COUNTERS, QueryLimit, epoch_seconds,
    gap_threshold, utc_text,
)


@dataclass(frozen=True, slots=True)
class Observation:
    time: int
    values: dict


def normalize_value(key, value, diagnostics):
    metric = METRICS[key]
    if value is None:
        diagnostics["unavailable_value" if metric.nullable else "invalid_value"] += 1
        return None
    if key == "boot_time":
        if type(value) is int and 0 <= value <= MAX_TIME:
            return value
    elif metric.encoding == "utc_timestamp":
        try:
            # Restic snapshot metadata can have fractional seconds and offsets.
            if isinstance(value, bytes):
                return epoch_seconds(value.decode("utf-8"), allow_fraction=True)
        except (ValueError, OverflowError):
            pass
    elif metric.encoding == "decimal_integer":
        if type(value) is int and 0 <= value < 2**63 and (key != "repository_format" or value in (1, 2)):
            return value
    elif type(value) in (int, float) and isfinite(value):
        if key in {"overall_saving", "compression_saving"} or value >= 0:
            return float(value)
    diagnostics["invalid_value"] += 1
    return None


def wire_value(key, value):
    if value is None:
        return None
    encoding = METRICS[key].encoding
    if encoding == "decimal_integer":
        return str(value)
    return utc_text(value) if encoding == "utc_timestamp" else value


def network_rate(previous, current, key):
    counter = RATE_COUNTERS[key]
    before, after = previous.values[counter], current.values[counter]
    boot = previous.values["boot_time"]
    elapsed = current.time - previous.time
    if (before is None or after is None or boot is None or boot != current.values["boot_time"]
            or after < before or not 0 < elapsed <= gap_threshold("system")):
        return None
    return (after - before) / elapsed


def latest_values(rows, keys):
    latest = rows[-1]
    return {
        key: wire_value(key, network_rate(rows[-2], latest, key) if len(rows) > 1 else None)
        if key in RATE_COUNTERS else wire_value(key, latest.values[key])
        for key in keys
    }


def _point(key, at, value, count, minimum=None, maximum=None):
    return {"at": utc_text(at), "value": wire_value(key, value), "count": count,
            "min": wire_value(key, minimum), "max": wire_value(key, maximum)}


def _add_gap(gaps, start, end, limit):
    if start >= end:
        return
    if gaps and start <= gaps[-1][1]:
        gaps[-1] = (gaps[-1][0], max(end, gaps[-1][1]))
    else:
        if len(gaps) >= limit:
            raise QueryLimit("Gap interval limit exceeded.")
        gaps.append((start, end))


def _observation_gaps(samples, key, start, end, limit, check):
    gaps = []
    previous = None
    interrupted = False
    threshold = gap_threshold(METRICS[key].scope)
    for at, value in samples:
        check()
        if value is None:
            interrupted = True
            continue
        left = start if previous is None else previous
        if interrupted or at - left > threshold:
            _add_gap(gaps, left, at, limit)
        previous = at
        interrupted = False
    if previous is None:
        _add_gap(gaps, start, end, limit)
    elif interrupted or end - previous > threshold:
        _add_gap(gaps, previous, end, limit)
    return gaps


def _slot(at, first, bucket):
    return (at - first) // bucket


def _bucket_points(samples, key, first, bucket, count, check):
    slots = [[] for _ in range(count)]
    for at, value in samples:
        check()
        if value is not None:
            slots[_slot(at, first, bucket)].append(value)
    use_mean = METRICS[key].aggregation == "mean"
    points = []
    for index, values in enumerate(slots):
        check()
        value = values[-1] if values else None
        if values and use_mean:
            try:
                value = fsum(value / len(values) for value in values)
            except OverflowError:
                # Rounded summands can overflow even when the exact mean is finite.
                value = mean(values)
        points.append(_point(key, first + index * bucket, value, len(values),
                             min(values, default=None), max(values, default=None)))
    return points


def _rate_series(rows, key, start, end, first, bucket, count, limit, check):
    points, gaps = [], []
    edge = start
    slots = [[] for _ in range(count)]
    valid_point = False
    if not bucket and rows and start <= rows[0].time < end:
        points.append(_point(key, rows[0].time, None, 0))
    for previous, current in zip(rows, rows[1:]):
        check()
        value = network_rate(previous, current, key)
        if not bucket and start <= current.time < end:
            points.append(_point(key, current.time, value, int(value is not None)))
            valid_point |= value is not None
        left, right = max(start, previous.time), min(end, current.time)
        if value is None or left >= right:
            continue
        _add_gap(gaps, edge, left, limit)
        edge = right
        if bucket:
            for index in range(_slot(left, first, bucket), _slot(right - 1, first, bucket) + 1):
                at = first + index * bucket
                overlap = min(right, at + bucket) - max(left, at)
                slots[index].append((value, overlap))
    _add_gap(gaps, edge, end, limit)
    if bucket and edge > start:
        for index, entries in enumerate(slots):
            check()
            weight = sum(seconds for _, seconds in entries)
            values = [value for value, _ in entries]
            mean = fsum(value * (seconds / weight) for value, seconds in entries) if entries else None
            points.append(_point(key, first + index * bucket, mean, len(entries),
                                 min(values, default=None), max(values, default=None)))
    elif not valid_point:
        points = []
    return points, gaps


def build_series(rows, keys, start, end, bucket, limit, check):
    first = start // bucket * bucket if bucket else start
    if not MIN_TIME <= first <= MAX_TIME:
        raise QueryLimit("Bucket starts outside the supported timestamp range.")
    count = (end - first + bucket - 1) // bucket if bucket else 0
    in_range = [row for row in rows if start <= row.time < end]
    if not bucket and len(in_range) > limit:
        raise QueryLimit("Point limit exceeded. Use an aggregated resolution.")
    series = []
    for key in keys:
        check()
        if key in RATE_COUNTERS:
            points, gaps = _rate_series(rows, key, start, end, first, bucket, count, limit, check)
        else:
            samples = [(row.time, row.values[key]) for row in in_range]
            gaps = _observation_gaps(samples, key, start, end, limit, check)
            if not any(value is not None for _, value in samples):
                points = []
            elif bucket:
                points = _bucket_points(samples, key, first, bucket, count, check)
            else:
                points = []
                for at, value in samples:
                    check()
                    points.append(_point(key, at, value, int(value is not None)))
        series.append({"metric": key, "points": points,
                       "gaps": [{"from": utc_text(left), "to": utc_text(right)} for left, right in gaps]})
    return {"from": utc_text(start), "to": utc_text(end), "bucket_seconds": bucket, "series": series}
