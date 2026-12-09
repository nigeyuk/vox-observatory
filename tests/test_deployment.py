from contextlib import closing
from configparser import ConfigParser
from datetime import datetime, timedelta, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from database import engine
from test_database import LEGACY_SYSTEM, sample


CHECKOUT = Path(__file__).resolve().parents[1]
RUNTIME = tuple(
    str(path.relative_to(CHECKOUT))
    for directory in ("collectors", "database", "renderers")
    for path in sorted((CHECKOUT / directory).glob("*.py"))
) + ("requirements.txt", "runtime_files.py")
GIT_ENV = {
    "PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_TERMINAL_PROMPT": "0",
}


class DeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(cls.enterClassContext(tempfile.TemporaryDirectory(prefix="vox-release-fixture-")))
        cls.repository = directory / "git-source"
        cls.repository.mkdir()

        def git(*args):
            return subprocess.run(
                ["/usr/bin/git", "-C", str(cls.repository), *args],
                env=GIT_ENV, check=True, capture_output=True, timeout=15,
            ).stdout

        git("init", "-q", "--template=")
        for relative in RUNTIME:
            destination = cls.repository / relative
            destination.parent.mkdir(exist_ok=True)
            destination.write_bytes((CHECKOUT / relative).read_bytes())

        def commit_object(message):
            git("add", "--", *RUNTIME)
            tree = git("write-tree").decode().strip()
            text = (
                f"tree {tree}\nauthor Fixture <fixture@example.test> 1700000000 +0000\n"
                "committer Fixture <fixture@example.test> 1700000000 +0000\n\n"
                f"{message}\n"
            ).encode()
            # Create only an unreferenced object in the disposable fixture repository.
            return subprocess.run(
                ["/usr/bin/git", "-C", str(cls.repository), "hash-object", "-w", "-t", "commit", "--stdin"],
                env=GIT_ENV, input=text, check=True, capture_output=True, timeout=15,
            ).stdout.decode().strip()

        cls.first = commit_object("fixture release one")
        cls.second = commit_object("fixture release two")
        schema = cls.repository / "database" / "engine.py"
        original = schema.read_text()
        schema.write_text(original.replace("SCHEMA_VERSION = 1", "SCHEMA_VERSION = 2"))
        cls.incompatible = commit_object("fixture incompatible version")
        schema.write_text(original)
        (cls.repository / "renderers" / "dashboard.py").write_text("""
import os
from pathlib import Path
import time
directory = Path(os.environ['VOX_OBSERVATORY_REPORTS'])
(directory / 'started').touch()
deadline = time.monotonic() + 10
while not (directory / 'finish').exists() and time.monotonic() < deadline:
    time.sleep(0.02)
""")
        cls.locking_release = commit_object("fixture holds an inherited runtime lock")
        (cls.repository / "runtime_files.py").unlink()
        (cls.repository / "runtime_files.py").symlink_to("/dev/null")
        cls.unsafe = commit_object("fixture contains a symlink")

    def setUp(self):
        self.sandbox = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="vox-deploy-fixture-")))
        self.root = self.sandbox / "managed"
        self.home = self.sandbox / "home"
        self.home.mkdir(mode=0o700)
        self.restic = self.sandbox / "restic-fixture"
        self.restic.write_text(
            '#!/bin/bash\n'
            'if [[ "$#" != 1 || "$1" != version || -v RESTIC_PASSWORD || -v SSH_AUTH_SOCK ]]; then exit 19; fi\n'
            'printf "%s\\n" "restic 0.18.1 fixture"\n'
        )
        self.restic.chmod(0o700)
        self.repository_lock = self.sandbox / "external-repository.lock"
        self.restic_environment = self.sandbox / "external.env"
        self.env = {
            "HOME": str(self.home), "PATH": "/usr/bin:/bin",
            "RESTIC_PASSWORD": "synthetic-sentinel",
            "SSH_AUTH_SOCK": str(self.sandbox / "unused-fixture-socket"),
        }
        self.python = str(Path(sys.executable).absolute())

    def tool(self, name, *args, expected=0, root=None):
        result = subprocess.run(
            [CHECKOUT / "scripts" / f"{name}.sh", "--root", str(root or self.root), *args],
            cwd=self.home, env=self.env, text=True, capture_output=True, timeout=25,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def install(self, **kwargs):
        return self.tool(
            "install", "--manager-python", self.python, "--restic", str(self.restic),
            "--repository-lock", str(self.repository_lock),
            "--restic-environment", str(self.restic_environment), **kwargs,
        )

    def stage(self, release, *args, **kwargs):
        return self.tool(
            "deploy", "--source", str(self.repository), "--python", self.python, "--release", release,
            *args, **kwargs,
        )

    def active(self):
        return json.loads((self.root / "active.json").read_text())

    def database(self):
        return self.root / "state" / self.active()["database"]

    def store(self, table, timestamp):
        fields = engine.TABLES[table]
        row = sample(fields, hostname=socket.gethostname(), timestamp=timestamp.isoformat(timespec="seconds"))
        engine.store_sample(table, row, path=self.database())

    def test_install_bundle_prerequisites_and_unsafe_paths(self):
        alias = self.sandbox / "alias"
        alias.symlink_to(self.root)
        self.install(expected=1, root=alias)
        self.assertFalse(self.root.exists())
        self.install()
        self.assertFalse(self.repository_lock.exists())
        self.assertFalse(self.restic_environment.exists())
        self.assertFalse((self.home / ".config").exists())
        for name in ("state", "backups", "reports", "releases", "cache", "units"):
            self.assertEqual((self.root / name).stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.root / "config.json").stat().st_mode & 0o777, 0o600)
        bundle = {file.name: file.read_bytes() for file in (self.root / "units").iterdir()}
        self.assertEqual(len(bundle), 4)
        self.install()
        self.assertEqual(bundle, {file.name: file.read_bytes() for file in (self.root / "units").iterdir()})
        self.assertNotIn(b"EnvironmentFile=", bundle["vox-observatory-collect.service"])
        self.assertIn(os.fsencode(f"EnvironmentFile={self.restic_environment}"), bundle["vox-observatory-repository.service"])
        for name, contents in bundle.items():
            unit = ConfigParser(interpolation=None)
            unit.read_string(contents.decode())
            if name.endswith(".service"):
                self.assertEqual(unit["Service"]["WorkingDirectory"], str(self.root))
                self.assertEqual(unit["Service"]["UMask"], "0077")
                self.assertIn(str(self.root / "deployment.py"), unit["Service"]["ExecStart"])
            else:
                self.assertEqual(unit["Timer"]["Unit"], name.removesuffix(".timer") + ".service")
        self.assertIn("prerequisites=ready", self.tool("preflight").stdout)
        self.restic.write_text('#!/bin/bash\nprintf "restic 0.0.0 fixture\\n"\n')
        self.assertIn("Restic version differs", self.tool("preflight", expected=1).stderr)
        self.restic.write_text('#!/bin/bash\nprintf "restic 0.18.1 fixture\\n"\n')
        (self.root / "state").chmod(0o777)
        self.assertIn("owned deployment directory", self.tool("preflight", expected=1).stderr)

    def test_generated_collector_service_failure_policy_and_timeouts(self):
        self.install()
        for name, timeout in (("collect", "45"), ("repository", "960")):
            with self.subTest(collector=name):
                unit = ConfigParser(interpolation=None)
                unit.read(self.root / "units" / f"vox-observatory-{name}.service")
                self.assertEqual(unit["Unit"]["OnFailure"], "vox-notify-failure@%n.service")
                service = unit["Service"]
                self.assertEqual(service["Type"], "oneshot")
                self.assertEqual(service["TimeoutStartSec"], timeout)
                self.assertNotIn("SuccessExitStatus", service)
                self.assertEqual(service["NoNewPrivileges"], "yes")
                self.assertFalse(service["ExecStart"].startswith("-"))

    def test_generated_collector_timer_schedules_and_persistence(self):
        self.install()
        schedules = (("collect", "*-*-* *:00/5:30 UTC"), ("repository", "*-*-* *:20:00 UTC"))
        for name, calendar in schedules:
            with self.subTest(collector=name):
                unit = ConfigParser(interpolation=None)
                unit.read(self.root / "units" / f"vox-observatory-{name}.timer")
                timer = unit["Timer"]
                self.assertEqual(timer["OnCalendar"], calendar)
                self.assertTrue(timer.getboolean("Persistent"))
                self.assertEqual(timer["AccuracySec"], "1s")

    def test_archive_uses_exact_commit_and_rejects_unsafe_artifacts(self):
        self.install()
        self.assertIn("full lowercase Git commit", self.stage("main", "--stage-only", expected=1).stderr)
        self.assertIn("Commit is absent", self.stage("0" * 40, "--stage-only", expected=1).stderr)
        self.assertIn("unexpected runtime artifact", self.stage(self.unsafe, "--stage-only", expected=1).stderr)
        self.assertEqual(list((self.root / "releases").iterdir()), [])
        self.stage(self.first, "--stage-only")
        self.tool("preflight", "--release", self.first)
        release = self.root / "releases" / self.first
        self.assertFalse((release / ".git").exists())
        self.assertFalse((release / "database" / "observatory.sqlite3").exists())
        self.assertEqual((release / "runtime_files.py").read_bytes(), (CHECKOUT / "runtime_files.py").read_bytes())
        self.assertFalse((self.root / "active.json").exists())
        (release / "runtime_files.py").write_text("# changed fixture\n")
        self.assertIn("does not match its manifest", self.tool("preflight", "--release", self.first, expected=1).stderr)

    def test_fresh_install_health_and_managed_report(self):
        self.install()
        self.assertIn("requires --fresh", self.stage(self.first, expected=1).stderr)
        self.tool("deploy", "--release", self.first, "--fresh")
        database = self.database()
        self.assertEqual(database.stat().st_mode & 0o777, 0o600)
        self.assertIn("health=unverified", self.tool("verify", "--structure-only").stdout)
        output = self.tool("verify", expected=1).stdout
        self.assertIn("system_metrics_freshness=unavailable", output)
        now = datetime.now(timezone.utc)
        self.store("system_metrics", now - timedelta(hours=1))
        self.store("repository_metrics", now + timedelta(hours=1))
        output = self.tool("verify", expected=1).stdout
        self.assertIn("system_metrics_freshness=stale", output)
        self.assertIn("repository_metrics_freshness=unavailable", output)
        self.store("system_metrics", now)
        self.store("repository_metrics", now)
        self.assertIn("health=healthy", self.tool("verify").stdout)

        result = subprocess.run(
            [self.python, "-B", "-E", "-s", self.root / "deployment.py", "run", "--root", self.root, "report"],
            cwd=self.home, env=self.env | {"VOX_OBSERVATORY_DATABASE": str(self.sandbox / "wrong.sqlite3")},
            text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        (report,) = (self.root / "reports").glob("observatory-*.png")
        self.assertTrue(report.read_bytes().startswith(b"\x89PNG"))
        self.assertFalse((self.sandbox / "wrong.sqlite3").exists())
        with closing(engine.connect(database)) as connection, connection:
            connection.execute("DROP INDEX idx_system_metrics_sample_identity")
        self.assertIn("sample identity index", self.tool("verify", "--structure-only", expected=1).stderr)

    def test_compatible_rollback_keeps_current_database(self):
        self.install()
        self.stage(self.first, "--fresh")
        recent = datetime.now(timezone.utc) - timedelta(seconds=2)
        self.store("system_metrics", recent)
        self.store("repository_metrics", recent)
        before = self.active()
        self.stage(self.second)
        self.assertEqual(self.active()["database"], before["database"])
        health = self.tool("verify", expected=1).stdout
        self.assertIn("system_metrics_freshness=awaiting-post-activation", health)
        self.assertIn("repository_metrics_freshness=awaiting-post-activation", health)
        self.stage(self.incompatible, "--stage-only")
        self.assertIn("schema is incompatible", self.tool("rollback", "--release", self.incompatible, expected=1).stderr)
        self.assertEqual(self.active()["release"], self.second)
        self.tool("rollback", "--release", self.first)
        self.assertEqual(self.active()["release"], before["release"])
        self.assertEqual(self.active()["database"], before["database"])
        with closing(engine.connect(self.database(), read_only=True)) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM system_metrics").fetchone()[0], 1)

    def test_legacy_migration_preserves_history_and_rejects_changed_source(self):
        self.install()
        self.stage(self.first, "--stage-only")
        source = self.sandbox / "legacy.sqlite3"
        with closing(engine.connect(source, create=True)) as connection, connection:
            connection.execute(LEGACY_SYSTEM)
            connection.execute("INSERT INTO system_metrics VALUES (NULL," + ",".join("?" * 19) + ")", list(range(19)))
        original = source.read_bytes()
        arguments = ("--release", self.first, "--source-database", str(source))
        self.tool("migrate", *arguments, expected=1)

        def candidate():
            output = self.tool("migrate", *arguments, "--quiesced").stdout.strip()
            match = re.fullmatch(r"migration_candidate=([0-9a-f]{32})", output)
            self.assertIsNotNone(match, output)
            return match[1]

        first = candidate()
        self.assertEqual(source.read_bytes(), original)
        self.assertFalse((self.root / "active.json").exists())
        self.assertTrue((self.root / "backups" / f"pre-migration-{first}.sqlite3").exists())
        with closing(engine.connect(source)) as connection, connection:
            connection.execute("UPDATE system_metrics SET cpu_percent=42")
        command = ("--release", self.first, "--migration")
        self.assertIn("source has changed", self.tool("deploy", *command, first, "--quiesced", expected=1).stderr)
        self.assertFalse((self.root / "active.json").exists())
        second = candidate()
        retained = self.root / "backups" / f"pre-migration-{second}.sqlite3"
        withheld = retained.with_suffix(".fixture-held")
        retained.rename(withheld)
        self.tool("deploy", *command, second, "--quiesced", expected=1)
        self.assertFalse((self.root / "active.json").exists())
        withheld.rename(retained)
        self.tool("deploy", *command, second, "--quiesced")
        with closing(engine.connect(self.database(), read_only=True)) as connection:
            self.assertEqual(connection.execute("SELECT id, cpu_percent FROM system_metrics").fetchone()[1], 42.0)
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
        with closing(engine.connect(source, read_only=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)
        self.assertTrue((self.root / "backups" / f"pre-migration-{first}.sqlite3").exists())

    def test_failed_migration_preserves_source_and_recovery_copy(self):
        self.install()
        self.stage(self.first, "--stage-only")
        source = self.sandbox / "unsupported.sqlite3"
        with closing(engine.connect(source, create=True)) as connection, connection:
            connection.execute(LEGACY_SYSTEM)
            connection.execute("ALTER TABLE system_metrics ADD COLUMN extra TEXT")
        original = source.read_bytes()
        result = self.tool(
            "migrate", "--release", self.first, "--source-database", str(source), "--quiesced",
            expected=1,
        )
        self.assertIn("Candidate schema migration failed", result.stderr)
        self.assertEqual(source.read_bytes(), original)
        self.assertFalse((self.root / "active.json").exists())
        self.assertEqual(list((self.root / "state").iterdir()), [])
        (backup,) = (self.root / "backups").glob("pre-migration-*.sqlite3")
        with closing(engine.connect(backup, read_only=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)

    def test_managed_job_holds_deployment_lock_until_exit(self):
        self.install()
        self.stage(self.locking_release, "--fresh")
        reports = self.root / "reports"
        process = subprocess.Popen(
            [self.python, "-B", "-E", "-s", self.root / "deployment.py", "run", "--root", self.root, "report"],
            env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 5
            while not (reports / "started").exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.02)
            self.assertTrue((reports / "started").exists())
            self.assertIn("lock is held", self.tool("deploy", "--release", self.locking_release, expected=75).stderr)
            with (self.root / "deployment.lock").open("rb") as second:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(second, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            (reports / "finish").touch()
            try:
                stdout, stderr = process.communicate(timeout=12)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise
        self.assertEqual(process.returncode, 0, stdout + stderr)
        self.tool("deploy", "--release", self.locking_release)
