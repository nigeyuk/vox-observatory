# Module 00 remediation report

**Recommendation — CONDITIONAL PASS for the local engineering foundation.**
Independent re-review and explicit maintainer acceptance are pending.
This is neither operational recovery acceptance nor approval to advance
to Module 01.

The audit reviewed `fd0eb19c7307d396abb4610486e76ed64acfccc3`.
Remediation was verified in the working tree based on
`618c8d1d9f680bd0455043b8c5f7fc8af4f79cd6`. The historical audit and
changelog evidence remain available. Verification took place before staging.
There was no live database migration, live Restic access, production
access, active unit change or external script change.
[Baseline audit](BASELINE-AUDIT.md) · [Remediation plan](REMEDIATION-PLAN.md)

## Finding dispositions

| Finding | Disposition | Evidence and remaining work |
|---|---|---|
| H1 | Resolved locally | Synthetic field-omission cases and empty/populated Restic 0.18.1 format v1/v2 repositories passed. Unknown compression is NULL, and omitted zero counts are accepted. |
| H2 | Partially resolved, external verification required | Both statistics commands use the same full IDs and validate counts and repository identity. Isolated cross-process lock contention returned 75 without creating a database. Verify that deployed writers use the expected inode and that skipped runs surface in service monitoring. |
| H3 | Partially resolved, external verification required | A file-backed backup included committed WAL data during a concurrent uncommitted write. Integrity, publication and counts passed. A runnable local Restic recovery rehearsal is prepared for the maintainer. Retained snapshot inclusion, operational restoration, and resumed service remain unverified. |
| M1 | Resolved locally | Both tables bootstrap together. System-only, repository-only and full legacy fixture migrations preserve rows and complete the schema. An integrity-checked pre-migration backup of a partial legacy database is supported. |
| M2 | Resolved locally | Unavailable network and CPU-count measurements remain NULL, measured zero remains zero, and uptime uses the Linux boot clock. Units and scope are documented. |
| M3 | Resolved locally | Repository ID and format are stored. Aggregate restore size and referenced blob bytes are explained separately. Snapshot series are exclusive for new samples, with dual-tagged local snapshots counted under Other and recorded separately. Reports keep repositories separate and label unidentified legacy history. |
| M4 | Resolved locally | One UTC reporting reference bounds both reads in one SQLite transaction. A writer committed between the queries without altering the report snapshot. Future exclusion, stale samples, gap breaks, and zero/unknown presentation passed. |
| M5 | Resolved locally | Explicit version 1 migration preserves history, IDs and ID sequences and rolls back on failure. New samples use deterministic same-identity handling. File-backed writer contention, rollback and concurrent bootstrap passed. |
| M6 | Resolved locally, deployment verification required | Synthetic failures produced sanitized outcomes. SQLite and published files were private, and unsafe paths were rejected. Verify service identity, journal handling, umask, executable and credential source on the target deployment. |
| M7 | Partially resolved, external verification required | The supported matrix, dependency provenance requirements, deployment and notification contracts, and evidence request are recorded. Pinned packages passed consistency checks locally. A clean, hash-verified install and sanitized service definitions are outstanding. |
| M8 | Resolved locally | The documented standard-library command discovered and ran 26 tests successfully. Failure and correction evidence appears below. |
| L1 | Partially resolved, remainder recommended for deferral | Restic subprocesses share a deadline and a snapshot-count limit. Reports remain limited to 24 hours. Benchmark repository scan time, lock hold, file growth and recovery time in an authorized test deployment. Set data and PNG retention as a separate policy to avoid removing historical measurements. |
| L2 | Resolved locally, crash durability unverified | The backup uses a publisher lock and both artifacts use file sync, atomic rename and directory sync. Prior valid output survived an injected pre-rename failure. Actual crash/power-loss behavior has not been tested. |
| I1 | Preserved | Independent module boundaries, runtime exclusions and audit history remain intact. Licensing remains a separate maintainer decision. |

## Files and architectural decisions

- **Added** `runtime_files.py`, `docs/REMEDIATION-PLAN.md`, `docs/REMEDIATION-REPORT.md`,
  `tests/test_foundation.py`, `tests/test_database.py`, `tests/test_collectors.py`,
  `tests/test_backup.py`, `tests/test_reporting.py` and `tests/rehearse_restic_recovery.py`.
- **Modified** `collectors/system_metrics.py`, `collectors/repository_metrics.py`,
  `database/engine.py`, `database/repository.py`, `database/backup.py`,
  `renderers/dashboard.py`, `README.md`, `DECISIONS.md`,
  `docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md` and `docs/RECOVERY.md`.
- Schema bootstrap and migration share one implementation. Migration
  runs one transaction and leaves legacy identity unknown. The first
  committed versioned sample wins for the same host and UTC second,
  plus repository ID for repository samples.
- The Restic ID set is fixed at listing time. Local flock coordinates
  participants on one inode. Skipped, failed and stored outcomes are
  distinct process statuses.
- The report retains the charcoal and orange theme and six panels.
  It uses the latest identified repository in the reporting window.
  Backup and report files share the same publication procedure.
  [Architectural decisions](../DECISIONS.md)

## Test evidence

Ubuntu 26.04.1 LTS on Linux amd64, Python 3.14.4, linked SQLite 3.46.1,
and Restic 0.18.1. Tests used temporary files, temporary Matplotlib
cache directories, synthetic input, and a disposable local repository.

| Phase | Command or method | Actual result |
|---|---|---|
| A | `.venv/bin/python -B -m unittest discover -s tests -v` and `.venv/bin/python -I -B -m pip --disable-pip-version-check --no-cache-dir check` | One compilation test passed. No broken installed requirements. |
| B | Same unittest command after database changes | First run stopped three migration assertions at fixture insertion because the legacy repository fixture supplied 22 values for 21 columns. Corrected the fixture to 20 values plus the ID. Rerun passed all six tests, including migration rollback and file-backed WAL contention. |
| C | Same unittest command, then `.venv/bin/python -B -c` with a temporary repository, isolated environment and `restic init --repository-version` | All 13 tests passed. Empty and populated repositories passed for both v1 and v2. |
| D | Same unittest command after backup changes | First run failed the WAL fixture's precondition because its keeper connection had never read the database. Added a read before the writer committed. Rerun passed all 18 tests, including the open-writer, publisher and pre-rename failure checks. The Restic recovery rehearsal was syntax-checked only. |
| E | Same unittest command after reporting changes | All 23 tests passed, including real Agg PNG generation, injected render failure, repository filtering, consistent reads and freshness checks. |
| F | Same unittest command, inline isolated CLI smoke and bootstrap stress checks, `git diff --check`, and installed-package consistency check | All 26 tests passed. The CLI smoke bootstrapped a temporary database, collected two real synthetic Restic snapshots, produced an integrity-checked SQLite copy and generated a complete PNG. Thirty fresh databases each bootstrapped with four simultaneous callers. Git whitespace and package consistency checks passed. |

The baseline audit records the original defect reproductions. The
failed attempts during implementation above were test-fixture errors.
No operational measurements were used to populate fixtures.

## Deployment, migration and rollback

1. Obtain approval for the target deployment and the live migration
   separately. Reproduce the toolchain and tests on an isolated
   installation. Confirm the effective environment, protected runtime
   paths and launcher treatment of exit 75.
2. Quiesce the target instance and preserve the old checkout plus a
   verified standalone recovery copy and the associated pre-change
   database files. Validate and migrate an isolated duplicate first
   with `python -m database.engine --migrate --database PATH`.
3. After approval, migrate the explicit path, compare schema, counts
   and history, then verify new collection and rendering. Normal
   initialization refuses an unversioned database with metrics tables.
   Configure owned runtime directories without other write access.
   A group-writable checkout directory can require a private state
   or report path before the hardened module will run there.
4. If verification fails, stop writers, preserve the failed database
   and its sidecars, and return to the matching prior checkout and
   verified pre-migration database. Keep any newer observations in
   the quarantined versioned database for later reconciliation.
   There is no automatic down-migration. [Deployment](DEPLOYMENT.md) ·
   [Recovery and rollback](RECOVERY.md)

## Security, dependencies and outstanding work

No dependencies were added or installed. The code uses standard-library
filesystem and locking facilities, the existing Python packages, and
the already installed Restic binary. Runtime paths need trustworthy
parents and local-filesystem semantics. Repository credentials stay
with the launcher. Raw Restic stderr, command arguments, and backend
messages are withheld from collector diagnostics. The application
still needs its approved launch-time identity, artifact provenance and
credentials policy verified in a deployment.

Before final acceptance, obtain independent re-review, confirm the
clean-install and external lock/service evidence, and record a
maintainer disposition for H3. External recovery verification remains
outstanding until a real, authorized restoration transcript is
available. Capacity benchmarks, retention, full reconstruction and
dependency vulnerability assessment remain open.
