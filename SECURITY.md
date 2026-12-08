# Security Policy

## Security principles

- Least-privilege execution.
- Encrypted network communications.
- Separation of credentials from source code.
- Restricted access to runtime data.
- Sanitised diagnostic information.

## Credentials

SMTP credentials, Discord webhooks, SSH private keys
and Restic passwords must remain outside the repository.

Credentials must never appear in generated reports,
diagnostic output or shared engineering evidence.

## Runtime data

Live databases, generated reports and operational logs
must not be committed to Git.

Historical databases must be protected using consistent
database backups and encrypted repository storage.

## Vulnerability reporting

Report security vulnerabilities privately to the
project maintainer.

Do not publish sensitive vulnerability details
without maintainer approval.

## Security review

All architectural changes must consider authentication,
authorisation, data exposure and privilege boundaries.

## Outstanding security work

- Independent security audit.
- Dependency vulnerability assessment.
- Remote metrics authentication design.
- Secure offline credential recovery.
- Report access control.
- Historical data retention policy.
