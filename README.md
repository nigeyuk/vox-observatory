# Vox Observatory

Infrastructure intelligence for the Vox Aeterna ecosystem.

## Overview

Vox Observatory is an independent, modular infrastructure
monitoring, historical analytics and reporting platform.

Its purpose is to provide accurate, measurable operational
intelligence across development and production environments.

## Current capabilities

- System metrics collection for CPU, memory, disk and network statistics.
- Restic repository statistics.
- Historical SQLite storage.
- Transaction-consistent database backups.
- Headless graphical report generation.
- Managed infrastructure release staging, activation, verification, migration
  and compatible rollback. The managed controller selects a versioned release
  and a separate SQLite database generation through one atomic `active.json`
  update. It generates collector units and timers for maintainer installation.
- An independent standard-library Python query engine and v1 API contract.
  The engine supports read-only, bounded queries against synthetic SQLite
  fixtures. It provides latest values, freshness, history, gaps and derived
  network rates.

## Technology

| Status | Technologies |
| --- | --- |
| Implemented | Python and psutil for collection, SQLite in WAL mode for history, Matplotlib with the headless Agg backend for PNG reports, and generated systemd user units for collector scheduling. Restic provides repository statistics and supports the separate operator-managed backup workflow. |
| Implemented web foundation | A standard-library Python reader using read-only SQLite with synthetic fixtures, an OpenAPI v1 contract and a versioned metric catalogue. |
| Candidate for Phase 01C-A1 | FastAPI, Starlette and Pydantic for the adapter, JSON Schema validation tooling for development, and a pinned pip bootstrap wheel for the offline trial. Exact candidates are in the committed locks below. |
| Planned | A FastAPI HTTP adapter and a React and TypeScript dashboard built with Vite. Implementation requires separate phase approval. |
| Proposed | Apache ECharts pending a prototype. Uvicorn and Nginx are options for a separately approved operational web deployment. |

## Architecture at a glance

```mermaid
flowchart LR
    subgraph infra["Infrastructure (implemented)"]
        collectors["System and Restic collectors<br/>systemd scheduling"] --> history[("Managed SQLite history")]
        history --> reports["Matplotlib PNG reports"]
        history --> recovery["Verified SQLite recovery copies"]
    end
    subgraph web["Web development (synthetic data only)"]
        fixtures[("Synthetic SQLite fixtures")] --> query["Read-only Python query engine"]
        contract["OpenAPI v1 and metric catalogue"] -.-> api["Future FastAPI adapter"]
        query -.-> api
        api -.-> dashboard["Future React dashboard"]
    end
```

Solid arrows show implemented data flow. Dotted arrows show future
integration. Web development and testing use only synthetic fixtures.
Operational data handoff needs separate approval.

## Design principles

- Accuracy before appearance.
- Lightweight and modular architecture.
- Independent, testable components.
- Secure credential management.
- Reproducible engineering evidence.
- No fabricated metrics.
- No unnecessary external service dependencies.

## Development status

Version: 0.1.0-dev

**Infrastructure.** The maintainer confirmed the historical managed
deployment, database migration and recovery verification. The engineering
record separately covers isolated deployment, history preservation and
compatible rollback. Current service health, the active release and database
generation, and the freshness of backups require current evidence.
[Managed deployment acceptance](docs/acceptance/MANAGED-DEPLOYMENT.md)

**Web platform.** The Phase 01B query engine and its corrective work are
accepted. Phase 01C-A1 has three committed candidate dependency locks at
`ca102e0`: [bootstrap](web/api/requirements/bootstrap.lock),
[runtime](web/api/requirements/runtime.lock) and
[development](web/api/requirements/dev.lock). The maintainer accepted the
dependency closure and lockfile structure in principle.
The exact candidates await independent review, and artifact acquisition and
offline installation require separate approvals. The gate records neither
artifact approval nor a successful installation. Phase 01C-B remains
unauthorized. [Acquisition gate report](docs/WEB-PHASE-01C-A1-ACQUISITION-GATE-REPORT.md) ·
[Phase 01B acceptance](docs/acceptance/WEB-PHASE-01B.md) ·
[Query engine guide](web/README.md)

Start with [project status](docs/PROJECT-STATUS.md) for the accepted baseline
and evidence gaps. See [architecture](docs/ARCHITECTURE.md),
[deployment and tests](docs/DEPLOYMENT.md), [recovery](docs/RECOVERY.md),
[roadmap](docs/ROADMAP.md), and [security](SECURITY.md).

## Ecosystem

Vox Observatory is independent of Vox Server and must not
become a mandatory dependency of the media distribution
service.

## Licence

Pending maintainer decision.
