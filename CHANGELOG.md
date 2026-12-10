# Changelog

## 0.1.0-dev - 2026-12-08

### Added

- Modular Python project structure.
- Historical SQLite database with WAL support.
- Five-minute system metrics collection.
- Hourly Restic repository metrics collection.
- Shared repository locking.
- Transaction-consistent SQLite backup utility.
- SQLite integrity verification.
- Headless Matplotlib rendering.
- Shared dark grey and orange visual theme.
- Six-panel infrastructure dashboard.
- External Gmail and Discord notification integration.
- Systemd collection services and timers.
- Development backup integration.
- Project governance and architectural documentation.

### Verified

- System metrics collection and persistence.
- Restic repository metrics collection.
- Systemd collector execution.
- SQLite backup preparation and integrity checks.
- Graphical dashboard generation.
- Development backup execution.

### Outstanding

- Final database restoration verification.
- Automated test suite.
- Independent code review.
- Automated graphical report delivery.
- Backup health analytics.
- Historical data retention.
- Multi-server monitoring.
- Live web dashboard.

## Managed deployment engineering - 2026-12-08 to 2026-12-09

- `324eba5` introduced private managed roots, exact-commit release staging,
  validated database migration and activation, verification, and compatible
  rollback. The engineering report records 33 tests on isolated fixtures.
- `1b9c5c2` added a bounded retry window for repository lock contention.
  `f0524cb` aligned the generated unit schedule, timeouts and failure
  notification policy with the operator's requirements. The completion
  report records 36 passing isolated infrastructure tests for the unit
  corrections.
- The maintainer accepted the repository engineering baseline at `5c38122`.
  Managed import and migration were exercised on synthetic databases,
  including preserved history, source drift rejection and rollback checks.
  The active production release, live migration transcript, and operational
  cutover acceptance record were unavailable for this update. See
  [managed deployment acceptance evidence](docs/acceptance/MANAGED-DEPLOYMENT.md).

## Web query engine and v1 contract - 2026-12-10

- `5c38122` contains the Phase 01B read-only Python query engine, v1 OpenAPI
  contract, metric catalogue and synthetic tests. The initial completion
  report records 21 query-engine tests and 36 infrastructure tests.
- The independent audit reproduced admission contention, incomplete schema
  validation, malformed-text handling and retry accounting defects. It also
  identified an OpenAPI compatibility issue. Phase 01B-R1 corrected all five
  findings. The corrective report records 32 query-engine tests and 36
  infrastructure tests. The earlier audit's independent rerun still records
  the initial 21 and 36 tests.
- Phase 01B and its corrective work are accepted. The Phase 01B-G gate is
  complete. The maintainer's Phase 01C-A authorization records Debbie's
  static source review passing. See [Phase 01B acceptance](docs/acceptance/WEB-PHASE-01B.md)
  for the distinction between reported runs and independent evidence.

## Phase 01C-A1 and repository maintenance

- The maintainer confirmed historical managed deployment, database migration
  and recovery verification. The acceptance record distinguishes those
  milestones from current operational health and the original isolated tests.
  [Managed deployment acceptance](docs/acceptance/MANAGED-DEPLOYMENT.md)
- Nigel confirmed MAINT-01 closed. MAINT-02 updates the README, status and
  acceptance records, and documents the command-specific approval exception
  for maintainer-authorized Git staging, commits and pushes.
- Commit `ca102e0` added the Phase 01C-A1 candidate bootstrap, runtime and
  development locks. The dependency closure and lockfile structure are
  accepted in principle. The exact candidate locks and artifact provenance
  remain subject to review, with separate acquisition and offline
  installation approvals. Phase 01C-B remains unauthorized.
  [Acquisition gate report](docs/WEB-PHASE-01C-A1-ACQUISITION-GATE-REPORT.md)

### Current outstanding work

Graphical report delivery, retention and advanced health analytics remain
open. The API, frontend, operational web deployment and multi-server
monitoring remain future phases. See [project status](docs/PROJECT-STATUS.md)
and the [roadmap](docs/ROADMAP.md).
