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

Integrate with the external infrastructure notification
engine for Gmail and Discord delivery.

### Scheduling

Systemd user services and timers execute collectors
independently of interactive terminal sessions.

## Data flow

Collectors -> Database -> Analytics -> Renderers
                                      -> Notifications

## Backup protection

The SQLite online backup API produces a consistent
recovery copy before the development backup executes.

The live database is excluded from ordinary file backups.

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
