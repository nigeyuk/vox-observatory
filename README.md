# Vox Observatory

Infrastructure intelligence for the Vox Aeterna ecosystem.

## Overview

Vox Observatory is an independent, modular infrastructure
monitoring, historical analytics and reporting platform.

Its purpose is to provide accurate, measurable operational
intelligence across development and production environments.

## Current capabilities

- Manually runnable system metrics collection.
- CPU, memory, disk and network statistics.
- Restic repository statistics.
- Historical SQLite storage.
- Transaction-consistent database backups.
- Headless graphical report generation.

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

The checkout contains local collector, backup and reporting
entry points. Scheduling and notification delivery depend on
external configuration and require deployment evidence.
Advanced analytics, multi-server monitoring and the live
dashboard remain planned.

See [deployment and tests](docs/DEPLOYMENT.md), the
[baseline audit](docs/BASELINE-AUDIT.md) and the
[remediation plan](docs/REMEDIATION-PLAN.md) and
[report](docs/REMEDIATION-REPORT.md).

## Ecosystem

Vox Observatory is independent of Vox Server and must not
become a mandatory dependency of the media distribution
service.

## Licence

Pending maintainer decision.
