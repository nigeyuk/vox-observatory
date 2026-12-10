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

## Web platform boundaries

### Implemented in Phase 01B

- The query engine reads synthetic schema-v1 SQLite fixtures using URI
  `mode=ro`, `query_only=ON` and `trusted_schema=OFF`. It checks private
  fixture paths, ownership, database identity and schema compatibility.
  A writable fixture directory can still contain SQLite-managed WAL and
  SHM sidecars. File checks alone cannot establish data provenance.
- SQL binds input values and uses allowlisted identifiers. Internal
  diagnostics count invalid data and unavailable observations using
  separate categories. The caller must keep these diagnostics internal.
- The engine bounds range, candidate rows including retries, metrics,
  points, gap intervals and materialized JSON `data` size. It uses a
  one-second monotonic deadline, up to two readers per process and one
  concurrent expensive historical query. See [query limits](web/README.md#execution-and-response-limits).
- Web development and tests use disposable synthetic fixtures exclusively.
  Operational databases and their copies stay outside this workflow.

### API and deployment requirements

- The API must authenticate callers and authorize each host and repository
  selection before querying. Its synthetic test identity mapping is confined
  to fixture testing. Dedicated readiness access, ingress identity, and
  trusted forwarding headers require separate review.
- The API must use sanitized errors and request identifiers and omit raw
  SQL, credentials, paths, internal diagnostics and database exception
  details. Enforce the byte cap on the complete uncompressed HTTP response,
  including metadata, before sending headers. The query-layer cap covers
  `data` only.
- A future web deployment requires an independently approved service
  identity, restricted operational data access, and a separate ingress and
  deployment decision. Review an approved snapshot handoff before granting
  any access to a live database. Keep backup and notification credentials
  outside the web process.
- Pin direct and transitive web dependencies in separate locks. Review
  licenses, wheel hashes, provenance and known vulnerabilities before
  installing packages in a web-only environment. Exact versions and artifact
  approval are pending Phase 01C-A review.

## Outstanding security work

- Independent security audit.
- Dependency vulnerability assessment.
- Remote metrics authentication design.
- Secure offline credential recovery.
- Report access control.
- Historical data retention policy.
