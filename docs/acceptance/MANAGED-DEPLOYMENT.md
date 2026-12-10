# Managed deployment acceptance record

## Scope and source

The accepted repository baseline is `5c381226e0c81a74b0ecf915fb1aef864c058547`,
as specified in the maintainer's MAINT-01 authorization. Managed release
engineering was introduced in `324eba59f6fe40dc6c8203f89cdf2f0579975023`.
The bounded repository lock wait was added in
`1b9c5c2e06ae0dc90a1cd42130eb3788829040ff` and the managed systemd settings
were reconciled in `f0524cbf8deb303708274cf66338080f588496a9`. This record tracks
the infrastructure source and evidence separately from web acceptance.

## Acceptance criteria

- Install a private controller and sealed unit bundle, preflight the toolchain,
  stage exact commits from the runtime allowlist, and validate artifacts.
- Bind the release and database generation atomically. Exercise shared
  runtime locking and exclusive deployment locking.
- Retain a pre-migration recovery copy and preserve historical rows, validate an
  isolated candidate, and retain a compatible rollback path.
- Demonstrate the intended collector schedules, timeouts, failure handling
  and file permissions in fixtures. Operational acceptance additionally
  requires evidence from the selected production installation, external
  backup capture, and a recorded restore rehearsal.

## Evidence and finding dispositions

| Item | Evidence and disposition |
|---|---|
| Managed install, staging, activation and rollback | Historical engineering report records 33 passing tests, including seven deployment tests. Coverage includes installation permissions, archive selection, integrity, fresh activation and same-schema rollback. [Engineering report](../DEPLOYMENT-ENGINEERING-REPORT.md#verification-evidence) |
| Managed import and migration | The reported isolated tests cover retained backup, preserved history, validation failure, source drift and rollback. The maintainer's subsequent confirmation is recorded below. |
| Lock handling and systemd unit corrections | The completion report records 36 passing isolated tests after restoring the system timer's 30-second offset, preserving repository minute 20, raising the repository timeout to 960 seconds, and restoring the failure hook. These are reported tests against generated files. [Completion report](https://chatgpt.com/space/page_ddcc4d2f86ac8191a9a104e5a816e29a) |
| Native unit and external integration checks | The earlier engineering report records a sandbox-blocked native unit verification. Effective live unit content, Bash and systemd environment equivalence, repository lock participants and notification delivery need sanitized operational evidence. |
| Recovery-copy verification | Earlier reports record successful isolated verification of standalone SQLite copies, including committed WAL data. The maintainer's subsequent confirmation is recorded below. [Historical recovery evidence](../RECOVERY.md#available-recovery-evidence) |

The maintainer cited Debbie's independent repository audit in the MAINT-01
authorization. The original audit was unavailable in the documentation review.
MAINT-01 covered tracked documentation, scripts and templates. Nigel later
confirmed MAINT-01 closed.
[Closure record](../WEB-PHASE-01C-A1-ACQUISITION-GATE-REPORT.md)

## Maintainer-confirmed historical operations

For MAINT-02, the maintainer confirmed the historical managed deployment,
database migration and recovery verification. This record attributes those
milestones to the maintainer. The original isolated test results remain
recorded above. A sanitized operational transcript and identifiers can be
retained here when available.

## Approval, residual risks and outstanding work

**Current operational health:** Unknown in this documentation review.
Current health evidence would identify the active release and database
generation, recent collector outcomes and backup freshness.
[Protected installation locations](../DEPLOYMENT.md#installation-and-evidence-status)

The deployment lock covers managed commands. Direct writers and readers
require maintainer quiescence for migration and recovery. Deployment
verification checks artifact integrity, schema and observation freshness.
External backup capture, notification delivery, host reconstruction and
power-loss durability require their own evidence. Retain any future
bare-metal rehearsal transcript with the release, snapshot and observed
recovery results. [Recovery runbook](../RECOVERY.md)
