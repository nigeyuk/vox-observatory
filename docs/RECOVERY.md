# Disaster recovery

Observatory publishes an integrity-checked SQLite recovery copy using the
online backup API. The source is opened read-only. The backup includes
committed WAL data. The staged copy is converted to standalone
rollback-journal mode, verified, synced, and atomically installed in the
destination directory. The default path is
`~/backup-infrastructure/state/observatory/observatory-backup.db`.
`VOX_OBSERVATORY_BACKUP` selects another file.

## Publication and Restic capture

- Use a directory owned by the service user and protected from other
  writers. Keep the recovery file and its stable `.lock` private. Use a
  local filesystem with SQLite, flock, atomic rename and directory sync
  semantics.
- The backup utility locks the publisher inode for the full copy and
  publication. A second publisher for the same target exits 75. Never
  replace or unlink the lock file. A copy, validation, sync or replacement
  failure before the rename leaves the previous file in place.
- The rename is the publication point. A subsequent directory-sync
  failure reports exit 1 with a distinct diagnostic. The new validated
  file can be visible, but crash durability is unconfirmed. Do not
  treat this outcome as a completed capture.
- The external launcher must run `python -m database.backup`, require
  exit 0, then capture the published file in Restic. If publishers
  can race before capture, use one coordinator for the entire
  copy-and-capture sequence. An external reader may acquire the
  publisher lock after the utility returns to hold the selected inode
  stable for capture. Do not hold that lock while starting the utility.
- Include only the final recovery copy. Exclude the live database, its
  WAL, SHM and rollback journal, the publisher lock, and staged
  temporary files. Record the resulting Restic snapshot ID, recovery
  copy age and publisher outcome. External sequencing and exclusions
  still require deployment evidence.

## Restore and rollback procedure

Perform the first rehearsal in an isolated, non-production environment.
A live cutover requires separate maintainer authorization.

1. Identify the authorized repository, snapshot ID and path of the
   published copy. Record its snapshot time and expected recovery point.
   Restore just that file into a new private staging directory.
2. Open the staged copy read-only. Run `PRAGMA integrity_check;` and
   require `ok`. Record `PRAGMA user_version;`, table names, row counts
   and timestamp bounds. Compare them with the publisher transcript or
   monitoring evidence. A valid SQLite file alone cannot establish
   completeness. If it predates the active schema, preserve the
   original staging copy and rehearse explicit migration on a duplicate.
3. On an isolated copy, resume collection and generate a report. Verify
   that earlier historical rows are present and a new sample can be
   written. Keep the tested original recovery artifact unchanged.
4. For an approved cutover, stop all processes that can write to or
   hold the active database open, including external launchers,
   collectors, backup jobs and the renderer. Verify quiescence locally
   before touching the database files. Record current permissions and
   publish a pre-cutover recovery copy if the existing source is usable.
5. Preserve the existing database and every associated `-wal`, `-shm`
   and `-journal` file together in a private quarantine directory on
   the same filesystem. Never pair an old WAL or SHM with a new
   database. Stage the validated standalone replacement in the active
   database's directory, enforce service ownership and mode `0600`,
   then rename and sync the containing directory using the approved
   runbook. Verify the installed file before allowing writers to resume.
6. Start collectors, verify history, a new observation, and a fresh
   report. Keep the quarantine and recovery artifacts until the
   maintainer accepts the cutover.
7. If verification fails, stop and verify quiescence again. Preserve
   the failed replacement and its sidecars separately. Restore the
   complete pre-cutover database and sidecars as a set with original
   permissions, or use the pre-cutover standalone copy if approved.
   Restore the matching code baseline if its schema differs. Resume
   services only after integrity and collection checks on that pair.

## Maintainer rehearsal with a disposable repository

Use the following from the checkout with the approved Restic binary.
The rehearsal creates a private temporary database and local repository,
publishes a recovery copy, backs it up, restores it into a separate
directory, verifies rows and integrity, and resumes writes to the
restored copy. It does not inherit a Restic endpoint or credentials.

```sh
PYTHONPATH=. .venv/bin/python -B tests/rehearse_restic_recovery.py
```

Archive the command, Restic version, snapshot ID, integrity result and
row checks. This synthetic rehearsal cannot establish that the
authorized external backup includes the operational recovery copy.
That verification remains outstanding, along with credential recovery
and full service reconstruction.
