# Web Phase 01B acceptance record

## Scope and baseline

Phase 01B implemented the standard-library read-only SQLite query engine,
v1 contracts and synthetic suites. Phase 01B-R1 corrected the five audit
findings. The accepted consolidated commit for both is
`5c381226e0c81a74b0ecf915fb1aef864c058547`. The initial reader and its corrections
are included in this commit. Separate intermediate acceptance commits were
not identified. Phase 01B-G is the completed source review and acceptance gate.

## Acceptance criteria

- Keep the reader independent of FastAPI, frontend dependencies and managed
  runtime code. Use disposable synthetic SQLite fixtures exclusively.
- Enforce read-only access, schema compatibility, strict value normalization
  and deterministic query results. Preserve exact counters, zero, null and
  missing observations.
- Preserve indexed range selection, rate interval semantics and gaps.
  Keep deadlines, admission and result bounds enforceable across retries.
- Keep the v1 OpenAPI contract and catalogue consistent. Pass query-engine
  and existing infrastructure suites and obtain independent source review.

## Finding dispositions

| Finding | Accepted corrective work |
|---|---|
| B-F01 historical admission | One expensive query per process acquires its permit before a reader slot. The overall two-reader ceiling and one-second deadline remain. |
| B-F02 schema and identity | Validate the rowid alias and identity indexes, then exclude invalid row IDs before deterministic ranking. A null sample-version marker alone cannot establish migration provenance. |
| B-F03 malformed text | Decode bounded timestamp bytes strictly. Omit malformed observations and return null for invalid optional snapshot timestamps, with internal counts limited to inspected data. |
| B-F04 retry row budget | Keep a cumulative candidate-row count across retries. Discard partial data and diagnostics from a failed attempt. |
| B-F05 contract evolution | Retain strict request allowlists and typed known response fields while permitting additive response fields and catalogue keys. Only an aggregated network rate may use an observation exactly at the upper bound to close a valid interval. |

[Independent audit](https://chatgpt.com/space/page_023e8fd4cf3c8191a9a06df6673ddc8e)
 · [Corrective completion report](https://chatgpt.com/space/page_442fea2e7d088191bca4fcfa33856319)

## Acceptance and evidence

| Evidence | What was established |
|---|---|
| Initial completion report | Reported 21 passing query-engine tests and 36 passing existing infrastructure tests. [Initial report](https://chatgpt.com/space/page_7e0d57d4ec288191ad87d5af2b53f250) |
| Independent acceptance audit | Independently reran 21 query-engine and 36 infrastructure tests on the initial reader. Reproduced the audit findings and withheld final acceptance at that point. [Audit](https://chatgpt.com/space/page_023e8fd4cf3c8191a9a06df6673ddc8e) |
| Corrective completion report | Reported 32 passing query-engine tests and 36 passing infrastructure tests. Its synthetic mixed benchmark completed an overview and one wide request while rejecting the second wide request at admission. [Corrective report](https://chatgpt.com/space/page_442fea2e7d088191bca4fcfa33856319) |
| Final independent source review | The maintainer's Phase 01C-A authorization states that Debbie's independent static source review passed. The original final review artifact is unavailable in the reviewed evidence. No independent runtime rerun is attributed to that static review. |

**Maintainer status:** Phase 01B and Phase 01B-R1 accepted. Phase 01B-G
completed. The next authorization was Phase 01C-A dependency investigation
and planning. API implementation, dependency installation and operational
deployment require separate authorization.

## Residual risks and outstanding work

The query deadline is cooperative and admission is per process. The
synthetic benchmarks do not establish multi-worker or production capacity.
The future HTTP adapter must enforce full-envelope bytes, authenticate
callers, authorize selectors, and sanitize responses. Operational data
handoff and ingress require separate review.
[Query engine guide](../../web/README.md) · [Current status](../PROJECT-STATUS.md)
