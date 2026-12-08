# Deployment engineering plan

The implementation starts from `b4e9c5c0bc27a7817116a9c290d4bafe1db89b2f`. The managed deployment is separate from the checkout, the prior operational installation, and external backup infrastructure. Implementation and verification use disposable local fixtures.

| Area | Design and verification |
|---|---|
| Installation | Create a new private root under an owned directory. Keep releases, database state, reports, cache, recovery copies and the systemd bundle separate. Reject unsafe paths and existing conflicting artifacts. |
| Prerequisites | Check the recorded Linux toolchain, execution identity, path permissions, Restic version, selected Python environment and exact pins. Access the approved Restic binary only for its version during preflight. |
| Releases | Stage a complete local Git commit identified by its full SHA. Extract only the application runtime allowlist. Validate its schema declaration, artifact hashes and externally prepared virtual environment before activation. |
| Coordination | Hold an exclusive deployment lock for mutations and a shared lock across each managed application invocation. A single atomic activation record binds the selected release to its database generation. |
| Migration | Create an integrity-checked SQLite copy, migrate a separate candidate, compare history, and verify that its source stayed unchanged before activation. Retain the source, backup and candidate. |
| Rollback | Repoint code only if the target release supports the current schema. Keep historical observations and direct incompatible cases to the separate recovery procedure. |
| Health | Check a coherent read-only snapshot for schema, integrity and fresh system and repository samples. Empty, stale and future-only histories cannot produce a healthy result. |
| Systemd | Generate a repeatable user-unit bundle from tracked templates. Keep credentials external and leave placement, reload and activation to a separately authorized operator. |

Release staging, activation, migration, rollback and health checks will
be exercised with synthetic local Git and SQLite fixtures. The
existing regression suite remains in place. Tests will not use the
operational installation, credentials, backup scripts or systemd
services.
