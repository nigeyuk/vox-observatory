# Vox Observatory Architecture

## Overview

Vox Observatory is an independent infrastructure
monitoring and historical analytics application.

## Components

### Collectors

Collect operational measurements from infrastructure
and application-specific data sources.

Current collectors:

- System metrics.
- Restic repository metrics.

### Database

SQLite provides persistent historical storage.

Current tables:

- system_metrics
- repository_metrics

WAL mode supports concurrent database access.

### Analytics

The existing renderer calculates coverage and flags gaps in its report window.
The independent web query engine derives network rates and aggregates
historical samples. Advanced health analysis, trend detection and forecasting
remain roadmap work.

### Renderers

Transform historical measurements into visual reports.

The current implementation uses Matplotlib with the
headless Agg backend and a shared graphical theme.

### Notifications

Gmail and Discord delivery are the responsibility of an
external notification engine. This checkout has no notification
implementation.

### Scheduling

The managed installer generates systemd user units for the system and
repository collectors. The maintainer places and enables those units separately.
Generated settings describe the contract. Operational scheduling and outcomes
require evidence from the deployed manager. [Deployment](DEPLOYMENT.md#external-systemd-contract)

## Managed infrastructure deployment

The managed controller lives in a private root outside the checkout and the
legacy installation. The stager archives allowlisted files from a full local
commit and records file digests, schema expectations and the release-specific
interpreter. Database generations live under `state/` outside the release.
The controller atomically publishes the selected release and database together
in `active.json`. Managed jobs hold a shared deployment lock through process
exit. Staging, migration, activation and rollback take the exclusive lock.

Compatible code deployment and rollback retain the active database. A schema
migration first retains an integrity-checked backup and prepares a separate
validated candidate. Its creation leaves the active pair in place. Activation
rechecks the candidate and preserved history before switching generations.
[Deployment workflow](DEPLOYMENT.md#managed-release-workflow) · [Recovery](RECOVERY.md)

```mermaid
flowchart LR
    Git[Reviewed local commit] --> Stage[Allowlisted managed release]
    Stage --> Selection[Atomic active.json release and database selection]
    Migration[Verified migration candidate] --> Selection
    Selection --> Jobs[Managed jobs under shared deployment lock]
    Timers[Systemd collector timers] --> Jobs
    Jobs --> DB[(Selected SQLite generation)]
    DB --> Report[PNG renderer]
    DB --> Copy[Validated standalone recovery copy]
    Copy --> Restic[External Restic capture]
    Jobs -->|Collector service failure| Notify[External notification handler]
```

## Backup protection

The SQLite online backup API produces an integrity-checked
recovery copy. The external backup workflow is responsible for
sequencing its publication before Restic capture and excluding
the live database and sidecars. Managed jobs publish the recovery copy under the
managed root's `backups/` directory. Restic sequencing, exclusions and retained
snapshot contents need separate evidence. The generated collector services
reference the external failure handler, which owns notification delivery.
[Recovery](RECOVERY.md#publication-and-restic-capture)

## Web platform

Phase 01B implements a separate standard-library Python reader for synthetic
schema-v1 fixtures. It opens short read-only transactions and preserves exact
integer values, freshness and gaps. Query limits bound time, concurrent readers
and materialized results. The versioned OpenAPI contract and metric catalogue
are tracked separately from the managed runtime allowlist.

The approved direction is a FastAPI adapter and a React/TypeScript frontend
built with Vite. The adapter will own authentication, selector authorization
and complete HTTP-response limits. ECharts is subject to prototype evaluation.
Future operational data access requires approval for the source handoff,
service identity and ingress. An approved snapshot handoff is the initial
design candidate. Operational databases and their copies are excluded from web
development. [Query engine guide](../web/README.md) · [Web security](../SECURITY.md#web-platform-boundaries)

```mermaid
flowchart LR
    Fixture[(Synthetic SQLite fixtures)] --> Reader[Implemented read-only query engine]
    Contract[Versioned API contract and metric catalogue] -.-> API[Proposed FastAPI adapter]
    Reader -.-> API
    API -.-> UI[Proposed React and TypeScript dashboard]
    Snapshot[Future approved data handoff] -.-> Reader
```

## Architectural boundaries

Observatory must not become a mandatory dependency
of Vox Server or its media distribution operations.

Monitoring failures must not directly interrupt
media delivery.

## Future architecture

Multi-server monitoring remains a separate future architecture decision.
It requires stable host identities, authenticated ingestion, deduplication,
clock-skew handling and a way to track repository observations from multiple
hosts without counting the same repository twice. Keep ingestion separate from
read queries. Additional telemetry may include backup and restore outcomes,
service checks, Vox Server instrumentation and MoQ measurements.
[Roadmap](ROADMAP.md)
