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
