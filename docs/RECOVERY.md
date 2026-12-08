# Disaster Recovery

## Source code protection

Git provides version control for application source
code and project documentation.

Runtime databases, credentials and generated reports
are deliberately excluded from Git.

## Database protection

The database.backup module uses the SQLite online
backup API to create a consistent database copy.

The resulting copy is verified with:

    PRAGMA integrity_check;

Current recovery copy:

    ~/backup-infrastructure/state/observatory/observatory-backup.db

The development backup workflow includes this copy
in the encrypted Restic repository.

## Recovery procedure

1. Identify a suitable Restic snapshot.
2. Restore the database into an isolated directory.
3. Verify database integrity.
4. Inspect historical record counts.
5. Stop Observatory collectors.
6. Preserve the existing database and associated files.
7. Restore the validated database using an approved
   recovery procedure.
8. Restart collectors.
9. Verify collection and reporting.

Never overwrite an active SQLite database.

## Outstanding verification

- Final Restic database restoration evidence.
- Complete application reconstruction.
- Systemd service reconstruction.
- Credential recovery.
- Fresh VM disaster recovery rehearsal.

Full disaster recovery acceptance remains pending.
