# Deployment engineering report

**Status — isolated implementation complete, pending independent review.**
The working tree is based on
`b4e9c5c0bc27a7817116a9c290d4bafe1db89b2f`. The application sources,
dependency pins and existing regression tests were preserved. A
pre-existing unrelated untracked file was left untouched.
[Deployment plan](DEPLOYMENT-PLAN.md)

## Implementation

| Utility | Behavior and failure boundary |
|---|---|
| `scripts/install.sh` | Creates a private managed root and a repeatable systemd user-unit bundle. An identical rerun verifies existing artifacts. A conflicting installation is left in place. |
| `scripts/preflight.sh` | Checks the platform, CPython, SQLite, Git, Restic version, paths and installation hashes. With a staged release it checks its attached virtual environment, exact pins and `pip check`. |
| `scripts/deploy.sh` | Archives an explicit full local Git commit into a release directory with a checksum manifest. First activation requires explicit empty bootstrap or a verified migration candidate. Compatible updates keep the current database. |
| `scripts/migrate.sh` | Requires a quiescence attestation, retains an integrity-checked SQLite backup and migrates a distinct candidate. It compares the original metric rows and ID sequences and leaves the active selection unchanged. Activation rechecks the source, backup, candidate and previous selection. |
| `scripts/rollback.sh` | Selects an earlier staged release only if it matches the current database schema and required sample identity indexes. The current measurements and database generation remain attached. |
| `scripts/verify.sh` | Verifies release and database structure, then checks system and repository sample freshness in one read transaction. Recent measurements from before activation do not qualify as deployment health. |

New files comprise the six entry scripts, the two deployment Python
modules, two systemd templates, seven automated tests in
`tests/test_deployment.py`, and the deployment plan and this report.
Existing deployment and recovery guides were extended.
[Operator workflow](DEPLOYMENT.md) · [Recovery procedures](RECOVERY.md)

### Design decisions

- One atomic record binds the release SHA, database generation and
  UTC activation time. Shared locks remain open through managed
  application execution. Mutations require the exclusive lock.
  Direct processes remain outside this lock contract.
- Code and Python environments are independent of persistent data.
  A schema migration publishes a candidate for review and activation.
  A rollback never automatically restores an older database over
  current measurements.
- The runtime Git archive contains an explicit application
  allowlist. Git transports are disabled during staging. Runtime
  state, recovery copies, logs and credentials are outside release
  artifacts. Release trust starts with an operator-approved SHA and
  verified environment.
- Version-controlled templates yield five-minute system and hourly
  repository user timers. A repository environment file is referenced
  by path and remains under external ownership. The utilities do not
  place units in a manager's configuration, reload the manager or
  enable services. [systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html) ·
  [systemd.timer](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html) ·
  [systemd.exec](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)

## Verification evidence

Environment was Ubuntu 26.04.1 LTS on Linux x86_64, CPython 3.14.4,
SQLite 3.46.1, Git 2.53.0, Restic 0.18.1 and systemd 259. Tests used
temporary private roots, disposable Git objects, synthetic SQLite
histories, and isolated command environments. The live database,
backup infrastructure, credentials and operational installation were
outside the test setup.

| Verification | Result |
|---|---|
| `.venv/bin/python -B -m unittest discover -s tests -v` | All 33 tests passed, including the original 26 and seven deployment tests. Tests exercised private and repeatable installation, exact Git selection, unsafe archives and paths, sealed artifacts, fresh and migrated databases, failed migration preservation, source drift and missing-backup rejection, same-schema rollback, runtime lock contention, health signals and managed PNG rendering. |
| `bash -n` for each entry script, Python in-memory compilation, `git diff --check`, and `.venv/bin/python -I -B -m pip --disable-pip-version-check --no-cache-dir check` | Passed. No dependencies were installed. |
| `systemd-analyze calendar --iterations=1 '*-*-* *:00/5:00 UTC' '*-*-* *:20:00 UTC'` | Both expressions parsed and normalized successfully. Tests also parsed the four generated unit files and checked their working directory, entry points, matching units and credential-file reference. |
| `systemd-analyze --user --man=no --generators=no verify` with a temporary unit path and synthetic targets | Blocked by sandbox socket-option restrictions. It reported `Operation not permitted` for `SO_PASSRIGHTS` and `SO_PASSCRED`. Full native validation remains outstanding. No active user manager was used or modified, and no escalation was requested. |

## Limitations and remaining risks

- Native unit loading, the real service account and timers, external
  locking, credentials supply and real Restic service behavior need
  separate deployment evidence. Data freshness verifies observations
  for the local hostname. It does not prove timer enablement,
  notifications or repository recoverability.
- The compatibility target is the recorded Linux toolchain and the
  current schema declaration and runtime-file layout. The release
  selector expects a SHA-1 commit ID. A changed application layout or
  unsupported database needs an explicit compatibility review.
- The selected virtual environment is external to the Git archive.
  Exact version and consistency checks do not establish package
  artifact provenance. Retain the approved environment and its
  separate provenance record for every rollback target.
- Migration and verification scan history. Large databases and
  constrained filesystems may require a measured maintenance window
  and sufficient space for a backup plus candidate. The tools leave
  prior database generations and recovery copies available.
- The lock only covers managed commands. Writers launched directly
  or by an earlier deployment must be quiesced by the maintainer.
  Activation and backup use atomic replacement and synchronization.
  Power-loss durability and operational recovery were not rehearsed.

No operational deployment, live migration, service manipulation,
credential access, sandbox escalation, commit or push was performed.
