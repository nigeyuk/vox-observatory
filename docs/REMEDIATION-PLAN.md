# Module 00 remediation plan

The [baseline audit](BASELINE-AUDIT.md) reviewed `fd0eb19c7307d396abb4610486e76ed64acfccc3`. Remediation began from `618c8d1d9f680bd0455043b8c5f7fc8af4f79cd6`. Keep the audit and its reviewed commit as historical evidence. Apply and verify phases in order with synthetic data and isolated paths. Changes to deployed code, migration of the operational database, and access to the live Restic repository require separate maintainer approval.

## Traceability and phase gates

| Finding | Phase | Required evidence |
|---|---|---|
| H1 | C | Restic 0.18.1 fixtures for empty, v1, v2, and omitted or invalid fields |
| H2 | C | Stable explicit snapshot IDs, contention outcomes, and a documented external lock contract |
| H3 | D | File-backed concurrent SQLite backup, failed publication preservation, and a restoration drill awaiting external evidence |
| M1 | B | Fresh and partially initialized SQLite databases have both metrics tables |
| M2 | C | Synthetic system fixtures cover unavailable network/CPU data and uptime behavior |
| M3 | C, E | Stable repository identity, exhaustive snapshot categories, and correctly scoped chart labels |
| M4 | E | A fixed UTC reference, consistent reads, and visible freshness and gaps |
| M5 | B | Explicit migration, history preservation, deterministic retry handling, WAL contention and rollback |
| M6 | B, C | Private runtime files, rejected unsafe paths, and sanitized operational outcomes |
| M7 | A | Recorded environment, dependency provenance requirements, deployment contracts and evidence gaps |
| M8 | A, F | Repeatable standard-library test discovery and recorded regression results |
| L1 | C, E, F | Collection budget, bounded report window, and documented measurement/retention limits |
| L2 | D, E | Coordinated backup publication, atomic PNG publication and failure tests |
| I1 | A, F | Preserve module independence, runtime exclusions and the historical audit |

Phase A verifies test discovery and the existing environment. Phase B exercises isolated file databases before collector changes. Phase C verifies the collector and its failure paths without a live repository. Phase D verifies local backup and prepares a Restic recovery rehearsal. Phase E verifies reporting against synthetic data. Phase F runs the full suite, records limitations, and gives an acceptance recommendation for independent review.

The external evidence request is in [Deployment](DEPLOYMENT.md). External recovery verification stays open until the maintainer supplies evidence or authorizes the isolated rehearsal. Keep the current installation and its data untouched throughout implementation.
