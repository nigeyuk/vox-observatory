# Vox Observatory web query engine

Phase 01B covers the standard-library Python reader and its synthetic SQLite fixtures. The [OpenAPI contract](contracts/openapi-v1.yaml) and [metric catalogue](contracts/metrics-v1.json) describe the future HTTP interface. The OpenAPI document uses JSON-compatible YAML so the contract can be inspected and tested without an extra parser.

Both history operations require `from`, `to`, `metrics`, and `resolution`. Requests use the declared metric allowlists. Responses validate their known fields and permit additive fields and new catalogue keys within v1. The 24-hour default belongs to the frontend.

## Query interface

Use `vox_observatory_web.query.QueryEngine` with an explicitly configured private fixture root and a schema-v1 database within that root. Use `readiness()`, `overview()`, `system_series()`, `repository_series()`, and `metric_catalogue()`. The reader accepts trusted internal hostnames and repository IDs obtained from a caller's inventory. Phase 01C owns public selector resolution, inventory exposure, authorization, and HTTP response envelopes. Omit `repository` in a query-layer overview to omit repository data. Pass `None` explicitly to select a legacy stream with NULL repository identity. Phase 01C must resolve an authorized default before calling the reader.

The result exposes `data`, the UTC `as_of` used in the query, and internal aggregate `diagnostics`. The future API adds authorized host and repository descriptors and source metadata. It must never copy internal diagnostics to its response.

## Time and provenance

The current and original collectors write complete UTC ISO timestamps at whole-second resolution. SQLite stores these values as TEXT, and schema v1 does not enforce the timestamp spelling. The series reader searches the existing host/time index with one day of padding on each side of the relevant UTC bounds, then normalizes accepted candidates and applies exact UTC comparisons. Latest reads walk the same index in reverse and stop when an earlier lexical candidate can no longer affect the selected UTC observations. The padding covers explicit offsets of less than 24 hours. It adds bounded candidate work and avoids applying a date function to the indexed column.

Accepted observation timestamps have a full date, a `T` separator, whole seconds, and an explicit `Z` or numeric offset. SQLite projects bounded timestamp bytes for strict decoding in the reader. Bad observation timestamps are excluded and counted as `invalid_timestamp`. A malformed optional snapshot timestamp becomes null and counts as `invalid_value` when the field is read. Snapshot metadata may have fractional seconds, which are converted to whole-second UTC wire precision. Diagnostic counts cover only inspected candidates and projected values from the selected attempt. Indexed bounds and the latest-read cutoff can exclude malformed spellings, and unselected rows or fields do not undergo metric normalization. These counts cannot measure corruption across the full database. Series inputs use a half-open range `[from, to)` and validate `to` against the same `as_of` returned to the caller.

The current insert path sets `sample_version=1`. Baseline migration copies original fields and leaves `sample_version` NULL. When observations in the same stream normalize to the same instant, prefer the versioned row and then the greater row ID. The reader excludes an invalid row ID before ranking. A NULL marker alone cannot establish that a row was migrated, and a row ID is not a collection timestamp.

Like managed deployment, readiness checks schema version 1 and the exact native partial unique index definitions. Managed deployment compares the full column lists to a release manifest. The reader checks its required columns and identity column types, requires UTF-8 and an `id` that aliases SQLite rowid, and checks the ascending binary host/time range indexes used by its queries. These checks validate compatibility without running an integrity scan.

## Gaps and rates

- For gauges and counters, a gap between two valid points spans the bracketing timestamps if an intervening observation is null or invalid, or if elapsed time exceeds 1.5 times the nominal cadence. A leading or trailing gap reaches the request edge when an invalid observation occurs on that side or the distance to the nearest valid point exceeds the threshold. A stream without valid values returns no points and one full-range gap.
- Gap intervals are clipped to the request range and touching intervals are merged. Their endpoints are line-break boundaries. A valid observation exactly on a gap endpoint remains available. A bucket can include valid observations on both sides of a gap. Clients must retain the break when drawing the bucket series.
- Raw rates attach a counter delta divided by elapsed time to the later observation. Use the nearest selected predecessor before `from` if it is within 450 seconds. An observation exactly at `to` may close a bucketed rate interval. It never supplies a raw point or a gauge at `to`. No observation after `to` contributes.
- A network interval is valid only when both counters exist, both boot times are known and equal, counters do not decrease, and elapsed time is positive and at most 450 seconds. Match counters by metric and observer. An unchanged counter gives a zero rate. Split valid intervals at bucket boundaries, weight each contribution by the overlap with the bucket and query range, and report the number of contributing intervals per bucket. Rate gaps show the complement of valid interval coverage.
- Emit one series entry per requested metric, in request order. Raw values preserve zero and null. Buckets with valid values report the catalogue aggregation and extrema, and empty buckets carry null with a count of zero when that series has valid data elsewhere. Byte and count values are decimal strings. Invalid source values become null and increment `invalid_value`; source-declared nulls in nullable fields increment `unavailable_value`. The catalogue's `nullable` describes expected source availability, while wire metric schemas also admit null after invalid data is sanitized.

## Execution and response limits

`Limits` centralizes the defaults and absolute maxima. A configuration may lower but cannot increase them. The 30,000 candidate-row budget is shared across an overview and all retry attempts, including timestamp padding, duplicates, and any network boundary row. A busy retry discards the unsuccessful attempt's data and diagnostics without restoring consumed row capacity. The engine caps output at 1,000 points **and** 1,000 gap intervals per metric. Exceeding a bound fails the query as a whole. Rate derivation retains at most one left-boundary observation. SQL projections bound individual values before Python materialization.

History is classified after request validation. Estimate candidate rows as the padded range divided by the stream cadence, rounded up, plus one boundary row. Padding includes the two indexed search days and the rate lookback when requested. Multiply estimated rows by the number of projected source columns plus the number of requested metrics plus twice the number of requested rates. A score of 60,000 or more requires the process-wide expensive-history permit. This estimate uses the configured cadence and can differ from actual row counts. The permit is acquired before either reader gate and held through result processing. One expensive query can run alongside ordinary work under the default two-reader ceiling. A waiting expensive request holds no reader slot. A lower reader configuration can reduce that capacity. Overview and readiness use ordinary admission.

Use one short read transaction for a combined response. The connection is opened with SQLite URI `mode=ro`, `query_only=ON`, and `trusted_schema=OFF`. Admission, retries after SQLITE_BUSY or SQLITE_LOCKED, SQLite's progress handler, and Python processing all refer to the same monotonic deadline. The engine closes the transaction before building the series response and releases admission on success and failure. Operating-system scheduling and local filesystem stalls can affect wall-clock completion. The deadline is checked cooperatively and is not a process watchdog. SQLite can manage transient WAL/SHM sidecars for these writable disposable fixture directories even with a read-only database connection.

The engine measures compact JSON bytes of the materialized `data` object against the result budget before returning. Phase 01C must independently encode **the entire response body** in UTF-8 once, including descriptors, `meta`, and the envelope. Measure the actual uncompressed bytes before sending headers or starting the response. Reject over-limit responses with a small, sanitized `422 query_limit` problem. Apply the cap to the final bytes sent before any optional compression rather than trusting a preliminary estimate or measuring only `data`. Use a bounded non-streaming response so a failure cannot send a partial success. Internal aggregate diagnostics and SQL/SQLite exception details must stay out of the public body.

Private fixture paths, database files, and sidecars are validated locally. These checks do not attest that a configured fixture is synthetic. The Phase 01 harness must create the input from synthetic definitions. Filesystem sandboxing, authentication, and an operational database handoff require separate deployment decisions.

## Verification commands

Run the following from the repository root with a disposable `TMPDIR`. For the Observatory regression suite, use the existing virtual environment and place all deployment fixtures outside the checkout under test.

```sh
PYTHONPATH=web/api/src:. python3 -B -m unittest discover -s web/api/tests -v
PYTHONPATH=web/api/src:. python3 -B web/api/tests/bench_query.py
.venv/bin/python -B -m unittest discover -s tests -v
```

The benchmark generates a fresh 90-day fixture, prints SQLite query plans, warms each query once, and reports the median and maximum of nine runs. It also reports completions, admission rejections, and deadline expirations for concurrent wide queries and mixed workloads. These local synthetic timings do not establish a production latency target or justify raising the one-second deadline.
