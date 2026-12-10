# Deployment

## Installation and evidence status

| Location | Role |
|---|---|
| `/home/nigel/projects/vox-observatory` | Development checkout and disposable test tooling. |
| `/home/nigel/vox-observatory-managed` | Protected managed operational installation. The controller uses a private root, staged releases and a separate selected database generation. |
| `/home/nigel/vox-observatory` | Protected legacy operational installation with direct application entry points. |

The managed tooling is part of the accepted source baseline. The available
repository evidence covers isolated installs, migration, activation and
rollback. This checkout does not establish the active production release,
current database generation or operational cutover outcome. See the
[managed deployment acceptance record](acceptance/MANAGED-DEPLOYMENT.md)
and [project status](PROJECT-STATUS.md).

The web reader and contracts stay outside the managed runtime allowlist.
Web API, frontend, ingress and deployment are outside the current
authorisation. [Web platform security](../SECURITY.md#web-platform-boundaries)

## Managed release workflow

The [deployment plan](DEPLOYMENT-PLAN.md) and
[engineering report](DEPLOYMENT-ENGINEERING-REPORT.md) cover this workflow.
The utilities below are for approved deployments. Run them as the
intended service user from a reviewed local checkout. Use a new
managed root outside the checkout, operational installation and
external backup tree.

### Installation and prerequisites

Prepare an approved virtual environment for each release separately.
Keep it at a stable absolute path for as long as the release can be
selected. The deployment utilities check the exact pins and run
`pip check`. They do not install or fetch packages, and the package
artifact provenance remains the operator's responsibility.

In the examples, `VOX_MANAGED`, `VOX_SOURCE` and
`VOX_RELEASE_PYTHON` are absolute paths to the new installation,
local Git checkout and approved interpreter. `VOX_RELEASE` is the
full lowercase Git commit SHA. `VOX_SHARED_LOCK` and
`VOX_RESTIC_ENV` are the approved external lock and environment-file
paths. Set them in the operator's shell before running the commands.
Paths inserted into systemd units use simple absolute path
components without spaces, shell metacharacters or symlinks in the
managed root. Keep the parent directory tree trusted.

```sh
scripts/install.sh --root "$VOX_MANAGED" --manager-python /usr/bin/python3 \
  --repository-lock "$VOX_SHARED_LOCK" --restic-environment "$VOX_RESTIC_ENV"
scripts/preflight.sh --root "$VOX_MANAGED"
scripts/deploy.sh --root "$VOX_MANAGED" --source "$VOX_SOURCE" \
  --release "$VOX_RELEASE" --python "$VOX_RELEASE_PYTHON" --stage-only
scripts/preflight.sh --root "$VOX_MANAGED" --release "$VOX_RELEASE"
```

The installer creates owned directories at mode `0700` and private
files at mode `0600`. Running it again with the same settings checks
the existing artifacts. A conflicting or incomplete installation is
preserved for inspection. Use a separate fresh root after determining
the cause of an interrupted install.

| Managed path | Purpose |
|---|---|
| `releases/<commit>/` | Verified runtime source and interpreter binding. Git metadata, untracked files and runtime data stay outside the artifact. |
| `state/` | SQLite database generations and their transient sidecars. |
| `backups/` | Recovery copies, pre-migration backups and migration attestations. |
| `reports/`, `cache/` | Published reports and Matplotlib cache. |
| `units/` | Reproducible systemd user-unit bundle. |
| `active.json`, `deployment.lock` | Release/database selection and shared/exclusive coordination. |

The local source must contain a complete commit and the declared
runtime files. Only the collectors, database and renderer modules,
`runtime_files.py` and `requirements.txt` in the controller's
[explicit allowlist](../scripts/deployment.py#L37-L42) are staged.
Branch names, tags, abbreviated hashes, missing
objects, symlinks in the runtime archive and incompatible virtual
environments fail staging. Preflight checks Linux x86_64, CPython,
linked SQLite, Restic's version, owned paths and installation
artifacts. A selected release also checks its own interpreter and
pins. Preflight does not connect to Restic or open the environment
file.

### Activate a release

For an intentionally empty installation:

```sh
scripts/deploy.sh --root "$VOX_MANAGED" --release "$VOX_RELEASE" --fresh
```

To retain existing history on first activation, use the import
procedure in [Recovery](RECOVERY.md). For an existing managed
installation, stage the new version, then run `deploy.sh` with
`--root` and `--release`. A compatible release reuses the exact
database generation. Schema changes require the separate migration
workflow. The tools use one nonblocking lock for staged changes,
migration, activation and rollback. Each managed job holds a shared
lock through application exit. Manager-side exit 75 with the
deployment-lock-busy diagnostic indicates a holder is still active.
Collector and backup skips also use exit 75, so check the diagnostic
before deciding whether to retry. Keep direct users of the database
quiescent during migration and activation.

### Systemd user-unit installation and verification

The installer renders two services and two timers from
[tracked templates](../deployment/systemd/). See the
[external systemd contract](#external-systemd-contract) for the
schedules, timeouts and failure handling. The managed launcher binds
the selected database, reports and cache before executing the
application. The repository service loads the separately provisioned
environment file through `EnvironmentFile=` and requires an existing
regular shared lock. Keep deployment Python and loader variables out
of the file. It should contain only operator-approved Restic and
backend settings. The installer never creates or reads it.

Preliminary inspection reported five simple assignments without
`export` prefixes, dollar syntax, backticks or backslashes. Before
activation, the maintainer must verify that the existing Bash loader
and systemd `EnvironmentFile=` provide equivalent values to the
repository collector. Record the result without exposing credentials.

On an isolated instance, verify that the existing notification
template is available to the intended user manager and delivers a
controlled test failure from each collector unit before managed
activation.

After separate authorization, an operator can place the four files
from `units/` into the intended account's systemd user-unit
directory. Verify that none of the destination names or drop-ins
belong to an existing deployment before copying or linking. With
the normal XDG directory layout, the destination is
`~/.config/systemd/user/`. Compare the installed files byte-for-byte
with the generated bundle. Run an offline unit check, then reload
and enable the two timers with the user manager if authorized.
Confirm effective unit content, next run times and journal outcomes.
Placement, manager reload and timer activation are outside these
utilities.

```sh
scripts/verify.sh --root "$VOX_MANAGED" --structure-only
scripts/verify.sh --root "$VOX_MANAGED"
```

The structural check verifies the deployed artifact, interpreter
and SQLite integrity and schema. It labels health unverified. The
full check uses one SQLite read transaction and reports system and
repository sample freshness for the local hostname. Healthy results
require observations from the activation second or later. Missing,
stale and future-only data cannot produce a healthy result. The
thresholds are 7.5 and 90 minutes respectively. This is a data health check.
Timer enablement, journal events and Restic reachability need
separate evidence.

## Supported baseline

The Module 00 compatibility target is Linux amd64 on Ubuntu
26.04.1 LTS, CPython 3.14.4, Python's linked SQLite 3.46.1, and
Restic 0.18.1. These are the versions observed in the existing
development environment. Other OS and tool versions are outside
the verified matrix. Record exact versions and architecture for
each deployment and evidence run.

## Python environment

Create an isolated virtual environment:

    python3 -m venv .venv

After approval, install the exact pins in `requirements.txt`
from the maintainer-approved Python package index or wheelhouse:

    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m pip check

Record the index or wheelhouse, platform, resolved artifact
hashes and toolchain provenance in approved deployment evidence.
Compare hashes to a trusted artifact manifest before deployment.
The pins describe the existing environment. A clean install and
a hash-verified artifact manifest remain to be demonstrated.

## Automated tests

From the checkout, with the existing virtual environment, run the infrastructure suite:

    .venv/bin/python -B -m unittest discover -s tests -v

Run the standard-library web query-engine suite against synthetic fixtures:

    PYTHONPATH=web/api/src:. python3 -B -m unittest discover -s web/api/tests -v

Tests use the standard library runner, synthetic inputs and
temporary state. Place deployment fixtures outside the checkout
under test. No live service, credentials or repository is required.

## Legacy and standalone entry points

Use these direct commands for the historical legacy workflow or disposable
development tests. The managed controller selects runtime paths through
`active.json`. Follow the managed workflow above for managed collection and
the [managed import runbook](RECOVERY.md#managed-import-migration-and-rollback)
for its database changes.

### Manual collection

Run from the application directory:

    .venv/bin/python -m collectors.system_metrics

Repository collection requires the external Restic
backup environment to be loaded first.

    .venv/bin/python -m collectors.repository_metrics

### Private runtime paths and migration

The legacy database default is `database/observatory.sqlite3`.
Prefer `VOX_OBSERVATORY_DATABASE` with an absolute path in the
service user's private state directory outside the checkout.
Existing database and sidecar files must be private regular files
owned by the execution user. Existing runtime directories must be
owned by that user and protected from group or world writes. Keep
their parent paths within a trusted directory tree. Existing
permissions are left for the operator to review.

For a fresh, non-production path, bootstrap both tables:

    .venv/bin/python -m database.engine --database /path/to/isolated/new.sqlite3

For a preserved, isolated legacy copy, run and verify the explicit
migration:

    .venv/bin/python -m database.engine --migrate --database /path/to/isolated/copy.sqlite3

Capture an integrity-checked pre-migration copy and record row
counts, timestamp bounds and hashes or equivalent row comparisons.
Run the same checks after migration before starting the new
collectors. For a live migration, first obtain separate approval
and follow the quiescence and rollback steps in [Recovery](RECOVERY.md).
Ordinary collector startup refuses legacy schemas.

Schema version 1 preserves the existing rows, IDs and duplicate
observations. Legacy repository identity is unknown and stays
NULL. New samples use the UTC second and hostname as their
identity, plus repository ID for repository observations. The
first committed row wins for that identity. Older code must not
write into the migrated database after a rollback.

### Graphical rendering

    .venv/bin/python -m renderers.dashboard

Reports default to the checkout's `reports/` directory. Set
`VOX_OBSERVATORY_REPORTS` to a protected output directory and
`MPLCONFIGDIR` to a writable private cache directory for the
service. Reports carry a timestamp and a unique suffix. Consumers
should match `observatory-*.png` and ignore temporary files.
The dashboard counts gaps over 1.5 times the expected interval
and uses that threshold for freshness. It displays the latest
identified repository within the report window without combining
its series with other repositories or unidentified legacy rows.
If only legacy observations exist they are marked accordingly.

## External systemd contract

- vox-observatory-collect.service
- vox-observatory-collect.timer
- vox-observatory-repository.service
- vox-observatory-repository.timer

The system timer uses `OnCalendar=*-*-* *:00/5:30 UTC`. The hourly
repository timer uses `OnCalendar=*-*-* *:20:00 UTC`. Both use
`Persistent=true` and `AccuracySec=1s`. The system service timeout
is 45 seconds. The repository service timeout is 960 seconds,
allowing up to 300 seconds for lock acquisition and 300 seconds for
collection, with 360 seconds of headroom. Both services use
`UMask=0077`, `NoNewPrivileges=yes` and
`OnFailure=vox-notify-failure@%n.service`. Deployment owns the service
account, working directory, interpreter path, credential source and
journal handling.

Collectors emit `status=success` (exit 0), `status=skipped`
(exit 75), or `status=failed` (exit 1). Systemd treats exit 75 as
a service failure and invokes the configured failure handler. A
skip produces no new observation. Notification policy for temporary
contention, duplicate observations, persistent skips and data
freshness remains a separate design decision.

## External dependencies

- Restic settings and credentials are supplied by the external
  launcher. Keep them out of unit arguments, Git and logs.
- Cooperating local repository writers must use the same lock
  inode and locking protocol. Never unlink or rotate an active
  lock file. A local lock does not coordinate other hosts.
- The collector defaults to `/usr/bin/restic` and
  `~/backup-infrastructure/backup.lock`. Use
  `VOX_OBSERVATORY_RESTIC` for an absolute executable path and
  `VOX_OBSERVATORY_REPOSITORY_LOCK` for a launcher-approved lock.
  Both scans use explicit full snapshot IDs and compare result
  counts. A deleted snapshot can fail a run. A newly added
  snapshot is outside the selected set until the next run.
- The backup workflow must include only the published Observatory
  recovery copy and exclude the live database and sidecars. The managed
  backup job publishes `backups/observatory-backup.db` under the managed
  root. See [publication and Restic capture](RECOVERY.md#publication-and-restic-capture).
- The notification engine owns delivery credentials, recipients
  and retries. The checkout has no Gmail or Discord delivery code.

## Evidence required from the maintainer

- Sanitized service and timer definitions, effective schedule and
  service identity, plus successful, skipped and failed run evidence.
- Redacted backup inclusion/exclusion configuration and sequencing,
  shared lock path and participants, repository format and Restic version.
- Sanitized notification trigger and success/failure contract if
  notification claims are to be verified.
- Approved artifact provenance and a clean installation record.
- An isolated Restic restore transcript with snapshot and integrity
  evidence and evidence of resumed collection and reporting.

Historical verification results remain in the [changelog](../CHANGELOG.md)
and [deployment engineering report](DEPLOYMENT-ENGINEERING-REPORT.md).
Current evidence and open checks are indexed in the
[managed deployment acceptance record](acceptance/MANAGED-DEPLOYMENT.md).

## Measurement contracts

| Data | Source, scope and units |
|---|---|
| CPU, load and uptime | psutil one-second CPU utilisation in percent, logical CPU count, OS 1/5/15-minute load averages and Linux boot-clock seconds. CPU count or uptime can be unavailable. Boot time is epoch seconds. |
| Memory, disk and network | psutil bytes and percentage gauges. Disk refers to `/`, with percentage based on user-available capacity. Network totals are cumulative system-wide bytes and can be unavailable or reset. They are not throughput. |
| Repository sizes | Restic restore-size across the selected snapshots and raw referenced blob bytes. Neither value is backend disk occupancy. Calculated saving is `1 − blob bytes / restore bytes` as a percentage. Zero denominators produce unavailable ratios. Compression metrics are separate and can be unavailable, notably on repository format v1. |
| Repository identity and categories | Repository ID and format come from Restic config. Development and configuration count exclusive local-host tags. Other includes remote, untagged and dual-tagged snapshots. The dual-tagged local subset is also recorded. File count follows Restic restore-entry semantics. |

Collection timestamps are UTC to the second. The Restic subprocess
sequence shares a 300-second deadline and a 10,000-snapshot argument
limit. Lock and database coordination can add time around that work.
The collector rejects over-limit sets rather than summing independently
deduplicated subsets.
