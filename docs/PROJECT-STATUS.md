# Vox Observatory project status

This record distinguishes repository verification, maintainer-confirmed
historical operations and current operational health.

## Baselines and acceptance

| Item | Status and evidence |
|---|---|
| Accepted engineering source | `5c381226e0c81a74b0ecf915fb1aef864c058547`, the baseline named by the maintainer and verified in the development checkout on 2026-12-10 UTC. |
| Managed infrastructure source milestones | `324eba59f6fe40dc6c8203f89cdf2f0579975023` introduced managed deployment. `1b9c5c2e06ae0dc90a1cd42130eb3788829040ff` added the bounded repository lock wait. `f0524cbf8deb303708274cf66338080f588496a9` reconciled managed units. These are included in the accepted source baseline. |
| Historical managed operations | The maintainer confirmed the managed deployment, migration and recovery verification. The engineering tests remain separately recorded as isolated results. [Managed deployment acceptance](acceptance/MANAGED-DEPLOYMENT.md) |
| Current production state | Unknown in this documentation review. A current status record would identify the active release and database generation, effective schedules, recent collector outcomes and backup freshness. |
| Web design gates | Phase 00 and Phase 01A accepted. [Phase 00](acceptance/WEB-PHASE-00.md) · [Phase 01A](acceptance/WEB-PHASE-01A.md) |
| Web implementation gate | Phase 01B and 01B-R1 accepted at the consolidated baseline. Phase 01B-G is complete. [Phase 01B acceptance](acceptance/WEB-PHASE-01B.md) |
| Current web phase | Phase 01C-A1. The dependency closure and lockfile structure are accepted in principle. Commit `ca102e0` contains the candidate bootstrap, runtime and development locks. Exact lock review, acquisition authorization, artifact verification and separate offline installation approval are pending in the gate record. Phase 01C-B remains unauthorized. [Acquisition gate](WEB-PHASE-01C-A1-ACQUISITION-GATE-REPORT.md) |
| Repository maintenance | Nigel confirmed MAINT-01 closed. MAINT-02 synchronizes the README, status and Git approval policy. Its changes are submitted for review before commit or push. [MAINT-01 closure](WEB-PHASE-01C-A1-ACQUISITION-GATE-REPORT.md) |

## Infrastructure workstream

- Keep a sanitized record of the maintainer-confirmed historical deployment,
  migration and recovery checks. Obtain current scheduling, collector and
  backup evidence through the maintainer when assessing operational health.
- Track external Restic capture, notification delivery and full bare-metal
  service reconstruction as separate evidence items.
- Review retention, backup health telemetry and report delivery independently
  of the web work. Assess managed freshness reporting for legacy timestamps
  with non-UTC offsets in [the deployment verification code](../scripts/deployment_db.py#L96).

The historical managed tests cover migration, integrity-checked backup
publication and compatible rollback on disposable fixtures. Current
operational health and measured recovery time need their own evidence.
[Managed acceptance](acceptance/MANAGED-DEPLOYMENT.md) · [Recovery](RECOVERY.md)

## Web workstream

- Review the committed Phase 01C-A1 candidates and verify auditing and
  attestation tooling on the acquisition host before approving downloads.
  Review wheel digests, provenance and advisory evidence before separately
  approving offline installation and compatibility testing.
- After authorization, implement the API adapter and verify selector
  authorization, sanitized HTTP responses, complete response-size limits,
  contract parity and concurrency. Review the API before frontend work.
- Evaluate ECharts in a prototype. Decide operational data handoff,
  service identity, authenticated ingress and independent web rollback before
  deployment. Nginx remains a proposal.
- Define fleet identity, ingestion, deduplication and retention before
  multi-server monitoring. Keep those decisions independent of Vox Server.

The query engine uses synthetic fixtures, per-process admission, and
cooperative deadlines. Synthetic benchmarks do not establish production
throughput or multi-worker capacity. A frontend and HTTP API are pending.
[Web roadmap](ROADMAP.md#web-platform-workstream) · [Query engine](../web/README.md)

## Engineering records

- [Architecture](ARCHITECTURE.md) and [architectural decisions](../DECISIONS.md)
- [Deployment and regression commands](DEPLOYMENT.md) and [security policy](../SECURITY.md)
- [Historical baseline audit](BASELINE-AUDIT.md), [remediation plan](REMEDIATION-PLAN.md)
  and [remediation report](REMEDIATION-REPORT.md)
- [Deployment plan](DEPLOYMENT-PLAN.md) and [deployment engineering report](DEPLOYMENT-ENGINEERING-REPORT.md)
