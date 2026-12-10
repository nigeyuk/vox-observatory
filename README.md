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

- Python
- SQLite
- psutil
- Matplotlib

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

**Infrastructure** maintains the collectors, SQLite history, recovery copies,
PNG reports and managed deployment tooling. Managed deployment and migration
have been exercised in isolated fixtures. The active production release,
operational scheduling, backup capture and notification outcomes require
separate evidence. See the [managed deployment record](docs/acceptance/MANAGED-DEPLOYMENT.md).

**Web platform.** The Phase 01B query engine and its corrective work are
accepted. Phase 01C-A dependency investigation has produced a proposal for review.
The FastAPI adapter, React dashboard and operational web deployment remain
future work. See the [web acceptance record](docs/acceptance/WEB-PHASE-01B.md)
and [query engine guide](web/README.md).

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
