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

Reserved for statistical analysis, health evaluation,
trend detection and forecasting.

### Renderers

Transform historical measurements into visual reports.

The current implementation uses Matplotlib with the
headless Agg backend and a shared graphical theme.

### Notifications

Gmail and Discord delivery are the responsibility of an
external notification engine. This checkout has no notification
implementation.

### Scheduling

The documented deployment uses external systemd user units.
Collector scheduling and its outcomes require evidence from
that deployment.

## Data flow

```text
Collectors -> SQLite -> PNG renderer
                   `-> SQLite backup utility -> recovery copy
```

Analytics and notification delivery are planned or external.

## Backup protection

The SQLite online backup API produces an integrity-checked
recovery copy. The external backup workflow is responsible for
sequencing its publication before Restic capture and excluding
the live database and sidecars. [Recovery](RECOVERY.md)

## Architectural boundaries

Observatory must not become a mandatory dependency
of Vox Server or its media distribution operations.

Monitoring failures must not directly interrupt
media delivery.

## Future architecture

- Multi-server telemetry collection.
- Secure remote metrics interfaces.
- Historical analytics.
- Interactive web dashboard.
- Vox Server and MoQ instrumentation.
