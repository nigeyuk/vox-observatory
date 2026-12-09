"""Manage a private Observatory deployment without invoking systemd."""

import argparse
import ast
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
from uuid import uuid4

from deployment_db import (
    DeploymentError, fingerprint, history, private_file, read_database,
    require_compatible, require_integrity, verify_health,
)


CHECKOUT = Path(__file__).resolve().parents[1]
DIRECTORIES = ("releases", "state", "backups", "reports", "cache", "units")
MANAGEMENT_FILES = ("deployment.py", "deployment_db.py")
UNIT_FILES = tuple(
    f"units/vox-observatory-{name}.{suffix}"
    for name in ("collect", "repository") for suffix in ("service", "timer")
)
PACKAGES = ("collectors", "database", "renderers")
RUNTIME_FILES = (
    "collectors/repository_metrics.py", "collectors/system_metrics.py",
    "database/backup.py", "database/engine.py", "database/repository.py",
    "renderers/dashboard.py", "renderers/theme.py", "requirements.txt", "runtime_files.py",
)
PYTHON_VERSION = "3.14.4"
SQLITE_VERSION = "3.46.1"
RESTIC_VERSION = "0.18.1"
SAFE_ENV = {
    "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PIP_CONFIG_FILE": "/dev/null",
    "PIP_DISABLE_PIP_VERSION_CHECK": "1", "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "",
}
JOBS = {
    "system": "collectors.system_metrics", "repository": "collectors.repository_metrics",
    "backup": "database.backup", "report": "renderers.dashboard",
}


class DeploymentBusy(DeploymentError):
    pass


def absolute_path(value):
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise DeploymentError("Managed and external paths must be absolute and contain no parent traversal.")
    return path


def unit_path(value):
    path = absolute_path(value)
    if not re.fullmatch(r"/[A-Za-z0-9_/+.\-]+", str(path)):
        raise DeploymentError("Systemd paths must use simple absolute path components.")
    return path


def owned_directory(path, *, private=True):
    info = path.lstat()
    mask = 0o077 if private else 0o022
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & mask:
        raise DeploymentError("Expected an owned deployment directory protected from other access or writes.")


def deployment_root(value, *, runtime=False):
    root = unit_path(value)
    if root.resolve() != root:
        raise DeploymentError("Deployment root must not use symlinks.")
    if runtime:
        if Path(__file__).resolve() != root / "deployment.py":
            raise DeploymentError("Use the installed controller to run a managed job.")
    elif root.is_relative_to(CHECKOUT) or CHECKOUT.is_relative_to(root):
        raise DeploymentError("Deployment root must be separate from the checkout and use no symlinks.")
    return root


def execute(arguments, *, cwd=None, timeout=30, reason):
    try:
        return subprocess.run(
            arguments, cwd=cwd, env=SAFE_ENV, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=timeout,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise DeploymentError(reason) from None


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def data(path):
    private_file(path)
    result = json.loads(path.read_bytes())
    if not isinstance(result, dict):
        raise DeploymentError("Invalid deployment metadata.")
    return result


def sync_directory(path):
    flags = os.O_RDONLY | os.O_DIRECTORY
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_data(path, content):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".deployment-", suffix=".tmp")
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(content, stream, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        try:
            sync_directory(path.parent)
        except OSError:
            raise DeploymentError("Metadata was published but directory durability is unconfirmed.") from None
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def locked(root, *, shared=False):
    lock = root / "deployment.lock"
    private_file(lock)
    with lock.open("rb") as stream:
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        try:
            fcntl.flock(stream, mode | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DeploymentBusy("Deployment lock is held.") from None
        yield stream


def _unit_bundle(root, config):
    templates = CHECKOUT / "deployment" / "systemd"
    service = (templates / "collector.service.in").read_text()
    timer = (templates / "collector.timer.in").read_text()
    units = {}
    jobs = (
        ("collect", "system", "system metrics", "*-*-* *:00/5:30", 45, ""),
        ("repository", "repository", "repository metrics", "*-*-* *:20:00", 960,
         f"EnvironmentFile={config['environment_file']}\n"),
    )
    for name, job, description, calendar, timeout, environment in jobs:
        unit = f"vox-observatory-{name}"
        common = {"DESCRIPTION": description, "UNIT": unit}
        for suffix, template, values in (
            ("service", service, common | {
                "ROOT": str(root), "PYTHON": config["manager_python"], "JOB": job,
                "TIMEOUT": str(timeout), "ENVIRONMENT": environment,
            }),
            ("timer", timer, common | {"CALENDAR": calendar}),
        ):
            units[f"units/{unit}.{suffix}"] = re.sub(r"@([A-Z]+)@", lambda m: values[m[1]], template)
    return units


def _managed_configuration(root):
    config = data(root / "config.json")
    if config.get("layout") != 1:
        raise DeploymentError("Unsupported managed deployment layout.")
    for directory in DIRECTORIES:
        owned_directory(root / directory)
    if set(config["files"]) != set(MANAGEMENT_FILES + UNIT_FILES):
        raise DeploymentError("Invalid installation artifact manifest.")
    for relative, expected in config["files"].items():
        artifact = root / relative
        private_file(artifact)
        if digest(artifact) != expected:
            raise DeploymentError("Management tool or systemd bundle has been modified.")
    return config


def install(args, root):
    owned_directory(root.parent, private=False)
    config = {
        "layout": 1,
        "manager_python": str(unit_path(args.manager_python)),
        "restic": str(absolute_path(args.restic)),
        "repository_lock": str(absolute_path(args.repository_lock)),
        "environment_file": str(unit_path(args.restic_environment)),
    }
    prerequisites(config)
    if root.exists():
        owned_directory(root)
        with locked(root, shared=True):
            existing = _managed_configuration(root)
            if {key: existing[key] for key in config} != config:
                raise DeploymentError("Existing installation has different settings.")
        print("installation=ready")
        return
    units = _unit_bundle(root, config)
    root.mkdir(mode=0o700)
    (root / "deployment.lock").touch(mode=0o600, exist_ok=False)
    with locked(root):
        for directory in DIRECTORIES:
            (root / directory).mkdir(mode=0o700)
        for name in MANAGEMENT_FILES:
            with (root / name).open("xb") as stream:
                stream.write(Path(__file__).with_name(name).read_bytes())
                stream.flush()
                os.fsync(stream.fileno())
        for relative, contents in units.items():
            with (root / relative).open("x") as stream:
                stream.write(contents)
                stream.flush()
                os.fsync(stream.fileno())
        config["files"] = {name: digest(root / name) for name in MANAGEMENT_FILES + UNIT_FILES}
        sync_directory(root / "units")
        write_data(root / "config.json", config)
        sync_directory(root.parent)
    print("installation=ready")


def prerequisites(config):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise DeploymentError("Validated deployment platform is Linux x86_64.")
    manager = config["manager_python"]
    command = "import platform,sqlite3; print(platform.python_implementation(), platform.python_version(), sqlite3.sqlite_version)"
    runtime = execute([manager, "-I", "-B", "-c", command], reason="Management Python is unavailable.")
    if runtime.decode().strip() != f"CPython {PYTHON_VERSION} {SQLITE_VERSION}":
        raise DeploymentError("Management Python or linked SQLite differs from the supported baseline.")
    execute(["/usr/bin/git", "--version"], reason="Local Git is unavailable.")
    output = execute([config["restic"], "version"], reason="Restic version check failed.")
    version = output.decode().split()
    if version[:2] != ["restic", RESTIC_VERSION]:
        raise DeploymentError("Restic version differs from the supported baseline.")


def valid_release(oid):
    if not re.fullmatch(r"[0-9a-f]{40}", oid):
        raise DeploymentError("Select a release by its full lowercase Git commit SHA.")


def runtime_manifest(release, oid, python):
    tree = ast.parse((release / "database/engine.py").read_text())
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in {"SCHEMA_VERSION", "SYSTEM_FIELDS", "REPOSITORY_FIELDS", "IDENTITY_COLUMNS"}:
                values[name] = ast.literal_eval(node.value)
    version = values.get("SCHEMA_VERSION")
    if type(version) is not int or version < 1:
        raise DeploymentError("Release has no supported explicit schema declaration.")
    return {
        "commit": oid, "schema": version, "python": str(python),
        "columns": {
            "system_metrics": ["id", *values["SYSTEM_FIELDS"], "sample_version"],
            "repository_metrics": ["id", *values["REPOSITORY_FIELDS"], "sample_version"],
        },
        "identities": values["IDENTITY_COLUMNS"],
        "files": {relative: digest(release / relative) for relative in RUNTIME_FILES},
    }


def release_at(root, oid):
    valid_release(oid)
    release = root / "releases" / oid
    owned_directory(release)
    for package in PACKAGES:
        owned_directory(release / package)
    manifest = data(release / ".release.json")
    for relative in RUNTIME_FILES:
        private_file(release / relative)
    if manifest != runtime_manifest(release, oid, absolute_path(manifest["python"])):
        raise DeploymentError("Staged release or release metadata does not match its manifest.")
    return release, manifest


def check_release_python(release, manifest):
    expected = {}
    for line in (release / "requirements.txt").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        pin = re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)", line)
        if pin is None or pin[1].lower() in {name.lower() for name in expected}:
            raise DeploymentError("Release requirements must contain distinct exact pins.")
        expected[pin[1]] = pin[2]
    program = """
import importlib.metadata as metadata, importlib.util, json, platform, sqlite3, sys
versions = {name: metadata.version(name) for name in sys.argv[1:]}
usable = all(importlib.util.find_spec(name) is not None for name in ('psutil', 'matplotlib'))
print(json.dumps([platform.python_implementation(), platform.python_version(), sqlite3.sqlite_version,
                  sys.prefix != sys.base_prefix, usable, versions]))
"""
    output = execute(
        [manifest["python"], "-I", "-B", "-c", program, *expected],
        reason="Release virtual environment or pinned dependencies are unavailable.",
    )
    if json.loads(output) != ["CPython", PYTHON_VERSION, SQLITE_VERSION, True, True, expected]:
        raise DeploymentError("Release Python, SQLite or installed dependency versions differ from the selected release.")
    execute([manifest["python"], "-I", "-B", "-m", "pip", "check"], reason="Release dependency consistency check failed.")


def stage(root, oid, source, python):
    valid_release(oid)
    target = root / "releases" / oid
    if target.exists() or target.is_symlink():
        release, manifest = release_at(root, oid)
        if python and str(absolute_path(python)) != manifest["python"]:
            raise DeploymentError("Release is already staged with a different interpreter.")
        return release, manifest
    if not source or not python:
        raise DeploymentError("Staging a new release requires --source and --python.")
    python = absolute_path(python)
    source = absolute_path(source).resolve()
    if source.is_relative_to(root) or root.is_relative_to(source):
        raise DeploymentError("Release source and deployment root must be separate.")
    git = ["/usr/bin/git", "-C", str(source)]
    if execute([*git, "cat-file", "-t", oid], reason="Commit is absent from the local repository.") != b"commit\n":
        raise DeploymentError("Requested Git object is not a commit.")
    archive = execute([*git, "archive", "--format=tar", oid, "--", *RUNTIME_FILES], reason="Could not archive the selected runtime files.")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".release-") as directory:
        staging = Path(directory) / "release"
        staging.mkdir(mode=0o700)
        with tarfile.open(fileobj=BytesIO(archive), mode="r:") as bundle:
            seen = set()
            for entry in bundle:
                if entry.isdir() and entry.name.rstrip("/") in PACKAGES:
                    continue
                if not entry.isfile() or entry.name not in RUNTIME_FILES or entry.name in seen:
                    raise DeploymentError("Git archive contains an unexpected runtime artifact.")
                seen.add(entry.name)
                path = staging / entry.name
                path.parent.mkdir(mode=0o700, exist_ok=True)
                with bundle.extractfile(entry) as source_file, path.open("xb") as destination:
                    shutil.copyfileobj(source_file, destination)
                    destination.flush()
                    os.fsync(destination.fileno())
            if seen != set(RUNTIME_FILES):
                raise DeploymentError("Git archive is missing runtime files.")
        manifest = runtime_manifest(staging, oid, python)
        check_release_python(staging, manifest)
        write_data(staging / ".release.json", manifest)
        for directory in PACKAGES:
            sync_directory(staging / directory)
        os.rename(staging, target)
        sync_directory(target.parent)
    return target, manifest


def database_at(root, name):
    if not re.fullmatch(r"metrics-[0-9a-f]{32}\.sqlite3", name):
        raise DeploymentError("Invalid database generation.")
    return root / "state" / name


def active_at(root):
    try:
        active = data(root / "active.json")
    except FileNotFoundError:
        return None
    valid_release(active["release"])
    database_at(root, active["database"])
    timestamp = datetime.fromisoformat(active["activated_at"])
    if timestamp.utcoffset() != timezone.utc.utcoffset(None):
        raise DeploymentError("Activation record requires a UTC timestamp.")
    return active


def run_release(release, manifest, *args, reason):
    return execute(
        [manifest["python"], "-B", "-E", "-s", *args], cwd=release, timeout=180, reason=reason,
    )


def backup_copy(release, manifest, source, target):
    program = "import sys; from database.backup import backup_database; backup_database(sys.argv[1], sys.argv[2])"
    run_release(release, manifest, "-c", program, str(source), str(target), reason="SQLite backup failed.")


def existing_source(root, args, active):
    if active:
        database = database_at(root, active["database"])
        if args.source_database and absolute_path(args.source_database).resolve() != database:
            raise DeploymentError("Migration with an active release must use its current database.")
        return database
    if not args.source_database:
        raise DeploymentError("First import requires --source-database.")
    path = absolute_path(args.source_database)
    if path.resolve() != path or path.is_relative_to(root) or path.suffix not in {".sqlite", ".sqlite3", ".db"}:
        raise DeploymentError("Import requires an explicit standalone database path outside the managed root.")
    return path


def migration(args, root):
    if not args.quiesced:
        raise DeploymentError("Migration requires confirmation that direct writers are quiesced.")
    release, manifest = release_at(root, args.release)
    check_release_python(release, manifest)
    active = active_at(root)
    source = existing_source(root, args, active)
    original = fingerprint(source)
    ident = uuid4().hex
    backup = root / "backups" / f"pre-migration-{ident}.sqlite3"
    candidate = database_at(root, f"metrics-{ident}.sqlite3")
    backup_copy(release, manifest, source, backup)
    if fingerprint(backup) != original or fingerprint(source) != original:
        raise DeploymentError("Source changed while the migration backup was prepared.")
    fd, name = tempfile.mkstemp(prefix=".migration-", suffix=".sqlite3", dir=candidate.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as destination, backup.open("rb") as previous:
            shutil.copyfileobj(previous, destination)
        run_release(release, manifest, "-m", "database.engine", "--migrate", "--database", str(temporary),
                    reason="Candidate schema migration failed; the source and backup were retained.")
        with read_database(temporary) as connection:
            require_integrity(connection)
            require_compatible(connection, manifest)
            if history(connection, original[1]) != original[2]:
                raise DeploymentError("Migrated database does not preserve the source rows and sequences.")
        result = fingerprint(temporary)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        os.rename(temporary, candidate)
        sync_directory(candidate.parent)
        write_data(root / "backups" / f"{ident}.json", {
            "release": args.release, "database": candidate.name, "source": str(source),
            "active": active, "original": list(original), "result": list(result),
        })
    finally:
        temporary.unlink(missing_ok=True)
        for suffix in ("-wal", "-shm", "-journal"):
            temporary.with_name(temporary.name + suffix).unlink(missing_ok=True)
    print(f"migration_candidate={ident}")


def migration_database(root, args, active):
    if not args.quiesced or not re.fullmatch(r"[0-9a-f]{32}", args.migration):
        raise DeploymentError("Migration activation requires a valid candidate and quiescence confirmation.")
    candidate = data(root / "backups" / f"{args.migration}.json")
    if (candidate["release"] != args.release or candidate["active"] != active
            or candidate["database"] != f"metrics-{args.migration}.sqlite3"):
        raise DeploymentError("Migration candidate does not match the selected release or current generation.")
    if active and candidate["source"] != str(database_at(root, active["database"])):
        raise DeploymentError("Migration candidate source is not the active database.")
    database = database_at(root, candidate["database"])
    if list(fingerprint(absolute_path(candidate["source"]))) != candidate["original"]:
        raise DeploymentError("Migration source has changed; create a new verified migration candidate.")
    backup = root / "backups" / f"pre-migration-{args.migration}.sqlite3"
    if list(fingerprint(backup)) != candidate["original"]:
        raise DeploymentError("The retained migration backup no longer matches the source history.")
    if list(fingerprint(database)) != candidate["result"]:
        raise DeploymentError("Migration candidate changed since validation.")
    return database


def validate_database(database, manifest, *, integrity=True):
    with read_database(database) as connection:
        require_compatible(connection, manifest)
        if integrity:
            require_integrity(connection)


def set_active(root, active, oid, database):
    pair = {"release": oid, "database": database.name}
    if active is None or any(active[key] != value for key, value in pair.items()):
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_data(root / "active.json", pair | {"activated_at": timestamp})
    print(f"active_release={oid}")


def activate(args, root, config):
    prerequisites(config)
    release, manifest = stage(root, args.release, args.source, args.python)
    check_release_python(release, manifest)
    if args.stage_only:
        print(f"staged_release={args.release}")
        return
    active = active_at(root)
    if args.migration:
        database = migration_database(root, args, active)
    elif active:
        if args.fresh:
            raise DeploymentError("A release is already active; fresh activation is unavailable.")
        database = database_at(root, active["database"])
    else:
        if not args.fresh:
            raise DeploymentError("First activation requires --fresh or a verified migration candidate.")
        if any((root / "state").iterdir()):
            raise DeploymentError("Managed state is already present; select a verified migration candidate.")
        database = database_at(root, f"metrics-{uuid4().hex}.sqlite3")
        run_release(release, manifest, "-m", "database.engine", "--database", str(database),
                    reason="Fresh database bootstrap failed; no release was activated.")
        sync_directory(database.parent)
    validate_database(database, manifest)
    set_active(root, active, args.release, database)


def rollback(args, root, config):
    prerequisites(config)
    active = active_at(root)
    if active is None:
        raise DeploymentError("There is no active release to roll back.")
    release, manifest = release_at(root, args.release)
    check_release_python(release, manifest)
    database = database_at(root, active["database"])
    validate_database(database, manifest)
    set_active(root, active, args.release, database)


def preflight(args, root, config):
    prerequisites(config)
    if args.release:
        release, manifest = release_at(root, args.release)
        check_release_python(release, manifest)
    print(f"platform=Linux-x86_64 python={PYTHON_VERSION} sqlite={SQLITE_VERSION} restic={RESTIC_VERSION}")
    print("prerequisites=ready externally_configured_restic=unverified")


def verify(args, root):
    active = active_at(root)
    if active is None:
        raise DeploymentError("No release has been activated.")
    release, manifest = release_at(root, active["release"])
    check_release_python(release, manifest)
    with read_database(database_at(root, active["database"])) as connection:
        version = require_compatible(connection, manifest)
        require_integrity(connection)
        activation = datetime.fromisoformat(active["activated_at"])
        statuses = {} if args.structure_only else verify_health(connection, since=activation)
    print(f"readiness=ready release={manifest['commit']} schema={version}")
    if args.structure_only:
        print("health=unverified")
        return 0
    for table, status in statuses.items():
        print(f"{table}_freshness={status}")
    healthy = all(status == "current" for status in statuses.values())
    print("health=healthy" if healthy else "health=degraded")
    return 0 if healthy else 1


def run_job(args, root, config, lock):
    active = active_at(root)
    if active is None:
        raise DeploymentError("No release has been activated.")
    release, manifest = release_at(root, active["release"])
    database = database_at(root, active["database"])
    validate_database(database, manifest, integrity=False)
    if args.job == "repository":
        if not any(os.environ.get(key) for key in ("RESTIC_REPOSITORY", "RESTIC_REPOSITORY_FILE")):
            raise DeploymentError("Restic repository settings are unavailable.")
        if not stat.S_ISREG(Path(config["repository_lock"]).lstat().st_mode):
            raise DeploymentError("The external repository lock must already be a regular file.")
    env = os.environ.copy()
    env.update({
        "VOX_OBSERVATORY_DATABASE": str(database),
        "VOX_OBSERVATORY_BACKUP": str(root / "backups" / "observatory-backup.db"),
        "VOX_OBSERVATORY_REPORTS": str(root / "reports"),
        "MPLCONFIGDIR": str(root / "cache"),
        "VOX_OBSERVATORY_RESTIC": config["restic"],
        "VOX_OBSERVATORY_REPOSITORY_LOCK": config["repository_lock"],
    })
    python = manifest["python"]
    os.chdir(release)
    os.set_inheritable(lock.fileno(), True)
    os.execve(python, [python, "-B", "-E", "-s", "-m", JOBS[args.job]], env)


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name):
        sub = commands.add_parser(name)
        sub.add_argument("--root", required=True)
        return sub

    sub = command("install")
    sub.add_argument("--manager-python", required=True)
    sub.add_argument("--restic", default="/usr/bin/restic")
    sub.add_argument("--repository-lock", required=True)
    sub.add_argument("--restic-environment", required=True)
    sub = command("preflight")
    sub.add_argument("--release")
    sub = command("deploy")
    sub.add_argument("--release", required=True)
    sub.add_argument("--source")
    sub.add_argument("--python")
    selection = sub.add_mutually_exclusive_group()
    selection.add_argument("--stage-only", action="store_true")
    selection.add_argument("--migration")
    selection.add_argument("--fresh", action="store_true")
    sub.add_argument("--quiesced", action="store_true")
    sub = command("migrate")
    sub.add_argument("--release", required=True)
    sub.add_argument("--source-database")
    sub.add_argument("--quiesced", action="store_true")
    sub = command("rollback")
    sub.add_argument("--release", required=True)
    sub = command("verify")
    sub.add_argument("--structure-only", action="store_true")
    sub = command("run")
    sub.add_argument("job", choices=JOBS)
    return parser.parse_args()


def main():
    args = arguments()
    os.umask(0o077)
    try:
        root = deployment_root(args.root, runtime=args.command == "run")
        if args.command == "install":
            install(args, root)
            return 0
        owned_directory(root.parent, private=False)
        owned_directory(root)
        shared = args.command in {"preflight", "verify", "run"}
        with locked(root, shared=shared) as lock:
            config = _managed_configuration(root)
            if args.command == "preflight":
                preflight(args, root, config)
            elif args.command == "deploy":
                activate(args, root, config)
            elif args.command == "migrate":
                migration(args, root)
            elif args.command == "rollback":
                rollback(args, root, config)
            elif args.command == "verify":
                return verify(args, root)
            elif args.command == "run":
                run_job(args, root, config, lock)
        return 0
    except DeploymentBusy as error:
        print(f"status=skipped reason={error}", file=sys.stderr)
        return 75
    except DeploymentError as error:
        print(f"status=failed reason={error}", file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, ValueError, SyntaxError, KeyError, TypeError, tarfile.TarError):
        print("status=failed reason=Deployment files, SQLite or tool metadata are unavailable or invalid.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
