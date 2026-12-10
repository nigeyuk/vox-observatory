# Vox Observatory project status

Last verification: 2026-12-10 UTC. This record distinguishes repository
evidence from operational evidence and maintainer authorization.

## Baselines and acceptance

| Item | Status and evidence |
|---|---|
| Accepted engineering source | `5c381226e0c81a74b0ecf915fb1aef864c058547`, the baseline named by the maintainer and verified in the development checkout. |
| Managed infrastructure source milestones | `324eba59f6fe40dc6c8203f89cdf2f0579975023` introduced managed deployment. `1b9c5c2e06ae0dc90a1cd42130eb3788829040ff` added the bounded repository lock wait. `f0524cbf8deb303708274cf66338080f588496a9` reconciled managed units. These are included in the accepted source baseline. |
| Current production release | Unavailable in the reviewed evidence. The protected managed root is `/home/nigel/vox-observatory-managed`. The legacy root is `/home/nigel/vox-observatory`. The active production SHA, database generation, cutover date and operational acceptance transcript need an approved, sanitized record. |
| Web design gates | Phase 00 and Phase 01A accepted. [Phase 00](acceptance/WEB-PHASE-00.md) · [Phase 01A](acceptance/WEB-PHASE-01A.md) |
| Web implementation gate | Phase 01B and 01B-R1 accepted at the consolidated baseline. Phase 01B-G is complete. [Phase 01B acceptance](acceptance/WEB-PHASE-01B.md) |
| Current web phase | Phase 01C-A dependency investigation and planning. The proposal has been delivered. Independent review, exact package and artifact approval, and the offline compatibility trial are pending. Phase 01C-B is not authorized. [Proposal](https://chatgpt.com/space/page_564700eb9c7081918a33a44094bd1a40) |
| Current repository task | MAINT-01 synchronizes documentation and governance. Debbie's review of the actual changes and Nigel's approval are required before committing or advancing. |

## Infrastructure workstream

- Obtain the sanitized production release and migration record, effective unit
  definitions and scheduling evidence. Confirm Restic environment equivalence,
  shared lock participants, and external notification delivery.
- Verify a retained Restic snapshot contains the published recovery copy.
  Rehearse restore and bare-metal service reconstruction, including credential
  recovery through the maintainer's approved process.
- Review retention, backup health telemetry and report delivery independently
  of the web work. Assess managed freshness reporting for legacy timestamps
  with non-UTC offsets in [the deployment verification code](../scripts/deployment_db.py#L96).

Managed tests establish migration, integrity-checked backup publication and
compatible rollback on disposable fixtures. They leave production operation,
encrypted snapshot contents, and time to recover unverified.
[Managed acceptance](acceptance/MANAGED-DEPLOYMENT.md) · [Recovery](RECOVERY.md)

## Web workstream

- Review the Phase 01C-A dependency closure, artifact attestations, hashes and
  advisory evidence. Approve any acquisition and offline trial separately.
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
