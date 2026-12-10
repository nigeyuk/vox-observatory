# Vox Observatory Architectural Decisions

## OBS-ADR-001: Independent architecture

Decision:
Vox Observatory is a standalone infrastructure monitoring
and analytics application.

Rationale:
Monitoring must evolve independently of Vox Server and
must not become a mandatory streaming dependency.

## OBS-ADR-002: Python implementation

Decision:
Use Python for the initial monitoring, analytics and
reporting implementation.

Rationale:
Rapid development, mature libraries and suitability for
low-frequency infrastructure metrics collection.

## OBS-ADR-003: Historical storage

Decision:
Use SQLite with WAL mode for historical metrics.

Rationale:
Lightweight persistent storage without requiring a
dedicated database server.

## OBS-ADR-004: Collection intervals

Decision:
Collect system metrics every five minutes and Restic
repository metrics hourly.

Rationale:
Balance historical resolution against resource usage.

## OBS-ADR-005: Database protection

Decision:
Use the SQLite online backup API, verify database integrity
and include the resulting recovery copy in Restic backups.

Rationale:
Avoid inconsistent copies of active SQLite databases.

## OBS-ADR-006: Graphical rendering

Decision:
Use Matplotlib with the headless Agg backend.

Rationale:
Generate graphical reports without a desktop environment.

## OBS-ADR-007: Visual identity

Decision:
Use a dark grey graphical theme with orange primary accents.

Primary palette:

- Background: #141414
- Panel: #242424
- Primary: #F97316
- Healthy: #22C55E
- Warning: #EAB308
- Critical: #EF4444

## OBS-ADR-008: Notification independence

Decision:
Reuse the existing infrastructure notification engine
for Gmail and Discord delivery.

Rationale:
Avoid duplicating authentication and notification logic.

## Open decisions

The list below records the original open decisions. Later ADRs record the
outcomes for migration and web technology. See [current project status](docs/PROJECT-STATUS.md)
for decisions still pending.

- Historical data retention.
- Multi-server communication architecture.
- Remote metrics authentication.
- Web dashboard technology.
- Report scheduling and retention.
- Database schema migration strategy.
- Statistical forecasting methodology.
- Project licensing.

## OBS-ADR-009 Explicit baseline migration

Bootstrap both metrics tables centrally and use SQLite
`user_version` for schema compatibility. Normal startup may
bootstrap an empty database. Existing baseline tables require a
path-explicit migration. Run the known table changes in one
transaction, retaining row IDs, stored values and ID sequences.
Keep legacy observations outside the new uniqueness indexes so
their duplicates remain historical evidence. For new observations,
the first successful write wins for a host and UTC second, scoped
to the repository ID for repository measurements.

This preserves historical evidence and keeps startup from silently
migrating an operational database.

## OBS-ADR-010 Restic measurement scope

Use the Restic config UUID, an explicit set of full snapshot IDs,
and the same set for both statistics calls. Record dual-tagged
local snapshots under Other and count that subset separately.
Serialize with cooperating local writers on the deployed lock and
distinguish contention from a stored observation.

This prevents same-count snapshot drift from silently substituting
a different selection. Local locking does not confer a cross-host
transaction.

## OBS-ADR-011 Runtime publication

Publish backup and report files using a same-directory staging file,
file sync, atomic rename, and directory sync. Keep the backup
destination stable under a dedicated publisher lock and give each
PNG a unique name. Use one SQLite read transaction for a fixed UTC
report window.

This makes visible output complete at publication and separates
durability, freshness and external capture from successful encoding.

## OBS-ADR-012 Managed infrastructure releases

**Status:** Implemented in the accepted engineering baseline. Operational
cutover evidence is tracked separately.

Install the managed controller and generated unit bundle into a private root
separate from the development checkout and legacy installation. Stage only
allowlisted runtime files from a full local Git commit. Each release binds an
approved interpreter and records artifact digests and schema expectations.
Keep state and recovery artifacts outside releases so code can be selected
independently of the data it uses. [Deployment guide](docs/DEPLOYMENT.md)

## OBS-ADR-013 Atomic release and database selection

**Status:** Implemented in the accepted engineering baseline.

Publish the release SHA, database generation and UTC activation timestamp in
one `active.json` record. Sync a staged metadata file, replace the selection
atomically, and sync the containing directory. Readers of the selection see a
coherent pair. A directory-sync failure after replacement leaves crash
durability unconfirmed. [Managed controller](scripts/deployment.py)

## OBS-ADR-014 Independent code deployment and database migration

**Status:** Implemented in the accepted engineering baseline.

Reuse the active database for schema-compatible code deployment and rollback.
Require explicit quiescence and a validated migration candidate to change the
database generation. Retain the integrity-checked pre-migration copy and the
prior generation. Recheck selection, source history, backup and candidate
before activation. This preserves a separate recovery path for schema changes.
[Recovery procedures](docs/RECOVERY.md#managed-import-migration-and-rollback)

## OBS-ADR-015 Shared deployment locking

**Status:** Implemented in the accepted engineering baseline.

Managed jobs, preflight and verification use a shared nonblocking deployment
lock. Mutating deployment commands use the exclusive lock. The managed
launcher passes its lock through the application process. Direct legacy jobs
and external launchers require separate quiescence. The deployment lock is
independent of the Restic repository coordination lock and the recovery-copy
publisher lock. [Managed controller](scripts/deployment.py)

## OBS-ADR-016 Independent web platform

**Status:** Approved direction. The query engine is implemented and accepted.

Separate the Python query layer, the proposed API adapter, and the proposed
frontend. The infrastructure collection and managed runtime stay independent
of the web platform. This permits separate releases and keeps a web outage
outside the collector and backup execution paths. [Phase 00 acceptance](docs/acceptance/WEB-PHASE-00.md)

## OBS-ADR-017 Web frontend technology

**Status:** React, TypeScript and Vite approved as the direction. Charting
library acceptance is pending prototype evidence.

Use React and TypeScript for typed, reusable dashboard components and Vite to
build the static frontend. Evaluate Apache ECharts against representative
history, accessibility and rendering costs before accepting it. Tailwind
remains optional. [Phase 01A acceptance](docs/acceptance/WEB-PHASE-01A.md)

## OBS-ADR-018 FastAPI adapter

**Status:** Approved direction. Dependency investigation is complete and its
proposal awaits review. API implementation requires separate authorisation.

Use an explicit FastAPI application factory as a thin adapter over the
independently testable Python query engine. Keep endpoint validation, public
selectors, authentication and HTTP responses in the adapter. Exact versions
and artifact approval remain part of Phase 01C-A. [Project status](docs/PROJECT-STATUS.md)

## OBS-ADR-019 Read-only Python query engine

**Status:** Implemented and accepted at `5c381226e0c81a74b0ecf915fb1aef864c058547`.

Use the Python standard library and read-only SQLite connections. Preserve
exact counters, nullable values, deterministic duplicate resolution, timestamp
normalization, and observed-versus-derived metric definitions. Keep this layer
independent of FastAPI and frontend libraries to verify it with synthetic
fixtures. [Query engine guide](web/README.md)

## OBS-ADR-020 Versioned REST contracts

**Status:** Version 1 contract accepted. HTTP implementation is pending.

Keep the OpenAPI contract and metric catalogue in the web workstream. Require
strict request validation, stable units and typed known response fields. Allow
backward-compatible response additions and new catalogue keys within v1.
Incompatible changes require a new major API version. [OpenAPI v1](web/contracts/openapi-v1.yaml)

## OBS-ADR-021 Synthetic web development data

**Status:** Approved development boundary.

Use only disposable synthetic fixtures in web development and tests. Keep
operational databases and their copies outside that boundary. Actual data
handoff, ingress and service identity require a separate operational review.
[Security policy](SECURITY.md#web-platform-boundaries)

## OBS-ADR-022 Independent web dependencies and deployment

**Status:** Isolation and independent rollback are approved directions.
Exact dependency versions, artifact provenance and ingress selection are pending.

Use web-specific, reproducible dependency locks and environments independent
of collector releases. Build and roll back web artifacts separately. Evaluate
Uvicorn and Nginx for an operational deployment, subject to separate approval.
Nginx is a proposal. [Web roadmap](docs/ROADMAP.md#web-platform-workstream)

## OBS-ADR-023 Query resource limits

**Status:** Implemented and accepted as provisional defaults for synthetic
workloads. Operational capacity remains to be measured.

Bound query time, admission, indexed candidate work, series points, gaps, and
materialized result bytes. Keep the one-second deadline and two-reader ceiling
per process, with one expensive history query admitted before it occupies a
reader slot. Count candidate work across busy retries. The future HTTP adapter
must cap its complete serialized response as a separate boundary.
[Query limits](web/README.md#execution-and-response-limits)
