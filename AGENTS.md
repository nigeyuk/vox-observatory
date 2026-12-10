# Mandatory Development and Agent Governance

## Authority

The project maintainer retains final authority over
architecture, dependencies, implementation and releases.

## File preservation

- Inspect existing files and Git status before making changes.
- Never silently replace or overwrite existing files.
- Preserve working implementations and historical evidence.
- Report conflicts before proceeding.
- Notify the maintainer before substantial file rewrites or replacements.
- Prefer targeted modifications over unnecessary rewrites.

## Development boundaries

- Work only within the explicitly authorised task.
- Keep Observatory independent of Vox Server.
- Do not modify production infrastructure without approval.
- Obtain approval before installing dependencies,
  performing privileged operations, committing or pushing.
- Obtain explicit, task-specific approval before upgrading dependencies,
  opening an HTTP listener, or changing networking, firewall or systemd
  configuration. The operational isolation and sandbox requirements below
  continue to apply.

## Metrics integrity

- Never fabricate operational measurements.
- Distinguish observed, calculated and estimated values.
- Identify missing, stale and incomplete data.
- Never represent unknown health as healthy.
- Document units, collection intervals and data sources.
- Preserve historical measurements.

## Security

- Never commit credentials or private keys.
- Never expose webhook URLs or authentication tokens.
- Keep runtime databases and generated reports outside Git.
- Redact sensitive information from diagnostic output.
- Apply least-privilege principles.

## Engineering quality

- Maintain modular, independently testable components.
- Record architectural decisions and their rationale.
- Record actual test commands, results and limitations.
- Preserve failed tests and subsequent verification evidence.
- Preserve historical engineering reports and their original results. Record
  later findings and acceptance decisions in separate records.
- Obtain independent review before module acceptance.
- Keep infrastructure and web-platform acceptance gates separate. Require
  independent source-code review before accepting an implementation phase.
- Obtain explicit maintainer approval before advancing
  to subsequent development modules.

## Reporting

Every change review must describe:

- Files added or modified.
- Implementation decisions.
- Tests performed.
- Known limitations.
- Security implications.
- Outstanding work.

## Mandatory Operational Isolation

Established: 2026-12-08

The authorised development workspace is `/home/nigel/projects/vox-observatory`.

The operational Observatory installation and all infrastructure outside the authorised development workspace are strictly off-limits for modification.

Protected resources include:

- `/home/nigel/vox-observatory`
- `/home/nigel/vox-observatory-managed`
- `/home/nigel/backup-infrastructure`
- `/home/nigel/.config/systemd`
- `/home/nigel/.config/restic`
- `/home/nigel/.config/vox-notifications`
- `/home/nigel/.ssh`
- `/etc`
- `/usr/local/sbin`

Agents must never:

- Modify operational source code or runtime databases.
- Modify backup or notification infrastructure.
- Start, stop, restart or reconfigure infrastructure services.
- Access credentials or private keys.
- Bypass sandbox restrictions or request elevation outside the Git exception
  below.
- Deploy application updates.
- Commit or push changes without explicit maintainer approval.

All development tests must use isolated temporary data, databases and test fixtures.
Web development and testing must use synthetic fixtures exclusively.
Agents must never access operational databases or use copies of operational
data for web development or testing.

All operational migrations, installations, deployments and rollbacks must be performed by the maintainer following independent review and explicit approval.

A successful regression test suite does not constitute operational deployment approval.

### Command-specific Git approval

Only when the maintainer explicitly authorizes the Git operation may an agent
request command-specific sandbox approval for `git add`, `git commit` or
`git push` in `/home/nigel/projects/vox-observatory`. If the sandbox blocks
a write to repository metadata, request approval for that exact command
with `require_escalated`. Pushes are limited to the approved
`nigeyuk/vox-observatory` repository on GitHub. Scope staging and commits
to the authorized files. Force pushes and remote changes are prohibited
under this exception.

Required execution policy:

- Sandbox: workspace-write
- Approval policy: never, except for the command-specific Git approval above
- Network access: disabled, except for the approved Git push above
- Additional writable roots: none

Any suspected violation must result in an immediate halt and a report to the maintainer.
