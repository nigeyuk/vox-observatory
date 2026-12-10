# Development Roadmap

Infrastructure and web development have separate acceptance gates. Acceptance of
an engineering baseline does not authorize operational changes or advancement
to the next phase. See [project status](PROJECT-STATUS.md) for evidence and
approvals.

## Infrastructure workstream

### Module 00 - Engineering Foundation

Status: Engineering foundation implemented. Infrastructure remediation and
operational evidence remain open.

- Repository establishment.
- Project governance.
- Architecture documentation.
- Dependency baseline.
- Existing implementation inventory.
- Independent review.

### Module 01 - Metrics and Persistence

Status: Collectors, SQLite history and managed deployment tooling are in the
accepted engineering baseline. The maintainer confirmed the historical
managed deployment, migration and recovery verification.
[Managed deployment acceptance](acceptance/MANAGED-DEPLOYMENT.md)

- System metrics collector.
- Repository metrics collector.
- Historical SQLite storage.
- Collection scheduling.
- Database recovery verification.
- Automated tests.

### Module 02 - Analytics and Health

Status: Planned

- Backup freshness monitoring.
- Service health evaluation.
- Network throughput calculations.
- Incident history.
- Historical data retention.

### Module 03 - Graphical Reporting

Status: Initial prototype implemented

- Shared graphical theme.
- Historical charts.
- KPI headline cards.
- Adaptive graph scaling.
- Configurable reporting periods.
- HTML and PDF reports.

### Module 04 - Automated Delivery

Status: Planned

- HTML email reports.
- Discord graphical attachments.
- Daily infrastructure health reports.
- Report archival and retention.

### Module 05 - Multi-Server Monitoring

Status: Proposed. Fleet architecture is tracked in web Phase 04.

### Module 06 - Interactive Web Dashboard

Status: Tracked in the separate web-platform roadmap below.

### Module 07 - Vox Server Integration

Status: Proposed

- Worker performance.
- Media distribution metrics.
- MoQ transport metrics.
- Relay performance.
- Listener statistics.

### Remaining infrastructure work

Current operational checks include effective collector schedules, recent
execution outcomes and recovery-copy freshness. External repository locking,
notification delivery, retained Restic capture and full bare-metal recovery
have separate evidence requirements. Report delivery, retention and advanced
health analytics remain separate decisions.
[Infrastructure evidence](acceptance/MANAGED-DEPLOYMENT.md)

## Web platform workstream

| Phase | Scope | Status |
|---|---|---|
| 00 | Architecture audit and boundaries | Accepted. [Record](acceptance/WEB-PHASE-00.md) |
| 01A | Contracts, metrics, fixtures and dependency direction | Accepted. [Record](acceptance/WEB-PHASE-01A.md) |
| 01B | Independent read-only query engine | Accepted. [Record](acceptance/WEB-PHASE-01B.md) |
| 01B-R1 | Correct the independent reader audit findings | Accepted in the Phase 01B baseline. [Record](acceptance/WEB-PHASE-01B.md#finding-dispositions) |
| 01B-G | Independent source review and acceptance gate | Completed. The maintainer recorded Debbie's static review passing. [Record](acceptance/WEB-PHASE-01B.md#acceptance-and-evidence) |
| 01C-A | Dependency investigation and API planning | Proposal delivered. The dependency closure and architectural refinements are accepted in principle. [Proposal](https://chatgpt.com/space/page_564700eb9c7081918a33a44094bd1a40) |
| 01C-A1 | Candidate locks and acquisition procedure | Current gate. Three candidate locks committed in `ca102e0`. Independent review and approved audit and attestation tooling are required before acquisition. Offline installation and compatibility testing require separate approval. [Acquisition gate](WEB-PHASE-01C-A1-ACQUISITION-GATE-REPORT.md) |
| 01C-B | FastAPI adapter implementation | Planned. Unauthorized. |
| 01C-C | Security and regression testing | Planned. Verify authorization, response boundaries, concurrency and contract parity. |
| 01C-G | API acceptance | Pending independent review and maintainer approval. |
| 01D | Frontend foundation | Planned. React, TypeScript and Vite. |
| 01E | Interactive dashboards | Planned. System and repository dashboards. |
| 01F | Advanced visualization | Planned. Chart library evaluation and configurable widgets. |
| 02 | Secure operational deployment | Proposed. Separate approval for ingress, service identity, data handoff and rollback. |
| 03 | Additional telemetry | Proposed. Collector outcomes, backup and restore evidence and service checks. |
| 04 | Multi-server monitoring | Proposed. Stable identities, authenticated ingestion and fleet retention. |

MAINT-01 is closed. MAINT-02 synchronizes repository documentation and
governance. The web workstream remains at the Phase 01C-A1 acquisition gate.
