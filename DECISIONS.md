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

- Historical data retention.
- Multi-server communication architecture.
- Remote metrics authentication.
- Web dashboard technology.
- Report scheduling and retention.
- Database schema migration strategy.
- Statistical forecasting methodology.
- Project licensing.
