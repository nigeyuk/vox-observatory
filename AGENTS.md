# Mandatory Development and Agent Governance

## Authority

The project maintainer retains final authority over
architecture, dependencies, implementation and releases.

## File preservation

- Inspect existing files and Git status before making changes.
- Never silently replace or overwrite existing files.
- Preserve working implementations and historical evidence.
- Report conflicts before proceeding.
- Prefer targeted modifications over unnecessary rewrites.

## Development boundaries

- Work only within the explicitly authorised task.
- Keep Observatory independent of Vox Server.
- Do not modify production infrastructure without approval.
- Obtain approval before installing dependencies,
  performing privileged operations, committing or pushing.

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
- Obtain independent review before module acceptance.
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
- Request elevated permissions or bypass sandbox restrictions.
- Deploy application updates.
- Commit or push changes without explicit maintainer approval.

All development tests must use isolated temporary data, databases and test fixtures.

All operational migrations, installations, deployments and rollbacks must be performed by the maintainer following independent review and explicit approval.

A successful regression test suite does not constitute operational deployment approval.

Required execution policy:

- Sandbox: workspace-write
- Approval policy: never
- Network access: disabled
- Additional writable roots: none

Any suspected violation must result in an immediate halt and a report to the maintainer.
