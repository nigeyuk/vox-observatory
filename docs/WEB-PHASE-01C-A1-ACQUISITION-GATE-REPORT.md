# Vox Observatory Phase 01C-A1 Acquisition Gate Report

MAINT-01 is closed on Nigel’s confirmation. The Phase 01C-A1 candidate locks are ready for review. The offline trial is pending separately authorized acquisition, independent verification and explicit installation approval. No wheels were downloaded, no environment was created, and FastAPI implementation has not started.

## Locks and compatibility

| Lock | Exact closure |
|---|---|
| `web/api/requirements/bootstrap.lock` | `pip==26.3.1` |
| `web/api/requirements/runtime.lock` | `fastapi==0.165.2`, `starlette==1.10.0`, `pydantic==2.14.4`, `pydantic-core==2.50.5`, `anyio==4.16.0`, `annotated-doc==0.0.7`, `annotated-types==0.8.0`, `typing-extensions==4.16.0`, `typing-inspection==0.4.5`, `opentelemetry-api==1.46.1`, `idna==3.21` |
| `web/api/requirements/dev.lock` | The same 11 runtime pins, plus `jsonschema==4.26.0`, `attrs==26.1.0`, `jsonschema-specifications==2025.9.1`, `referencing==0.37.0`, `rpds-py==2026.9.1` |

All 17 selected filenames, official PyPI wheel URLs and published SHA-256 digests are in the locks and reproduced below. All digests match the proposal. Dependency specifiers, environment markers and wheel tags were checked against GIL-enabled CPython 3.14.4, Linux x86-64, glibc 2.43. The two native wheels use `cp314-cp314` and require glibc 2.17 or later. The other 15 use `py3-none-any`. Host SQLite reports 3.46.1. The runtime and development locks have identical runtime pins and hashes. Separate installations remain part of the trial. Both locks exclude HTTPX, httpcore, certifi, Uvicorn, Nginx and all optional extras. [Phase 01C-A proposal](https://chatgpt.com/space/page_564700eb9c7081918a33a44094bd1a40)

## Security, provenance and licensing

The 2026-12-10 UTC review covered PyPI release metadata, OSV records, the GitHub Advisory Database and upstream advisories. The reviewed advisories did not identify an affected selected pin. Additional checks included AnyIO’s three fixes in 4.14.2, the follow-up idna fix in 3.15, and OpenTelemetry API fixes in 1.45.1 and 1.45.2. The selected FastAPI, Starlette, Pydantic and pip pins are above the reviewed affected ranges. Exact-version automated scans and the audit of bundled components remain pending on the acquisition host. [FastAPI](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r) · [Starlette](https://github.com/advisories/GHSA-82w8-qh3p-5jfq) · [Pydantic](https://github.com/pydantic/pydantic/security/advisories) · [AnyIO on OSV](https://osv.dev/vulnerability/PYSEC-2026-4025) · [idna](https://github.com/advisories/GHSA-65pc-fj4g-8rjx) · [OpenTelemetry on OSV](https://osv.dev/vulnerability/GHSA-mf5v-w3w3-f6cg) · [pip](https://github.com/advisories/GHSA-qwm4-qh6w-59xr)

PyPI displays publisher attestations for 12 of the 17 selected wheels. Five wheels need individual provenance approval against their exact digest.

| Wheel without an attestation | Supporting evidence |
|---|---|
| FastAPI 0.165.2 | Trusted Publishing on PyPI and a matching upstream release tag. [PyPI](https://pypi.org/project/fastapi/0.165.2/#files) · [Release](https://github.com/fastapi/fastapi/releases/tag/0.165.2) |
| Pydantic Core 2.50.5 | Trusted Publishing on PyPI. Pydantic 2.14.4 pins this Core version exactly. [PyPI](https://pypi.org/project/pydantic-core/2.50.5/#files) · [Parent metadata](https://pypi.org/pypi/pydantic/2.14.4/json) |
| annotated-doc 0.0.7 | Trusted Publishing on PyPI and link to the upstream project. [PyPI](https://pypi.org/project/annotated-doc/0.0.7/#files) |
| annotated-types 0.8.0 | PyPI records a Twine upload without Trusted Publishing and links the upstream project. [PyPI](https://pypi.org/project/annotated-types/0.8.0/#files) |
| OpenTelemetry API 1.46.1 | PyPI records a Twine upload without Trusted Publishing. Upstream has a matching release tag. [PyPI](https://pypi.org/project/opentelemetry-api/1.46.1/#files) · [Release](https://github.com/open-telemetry/opentelemetry-python/releases/tag/v1.46.1) |

The declared licenses are MIT, BSD-3-Clause for Starlette and idna, PSF-2.0 for typing-extensions, and Apache-2.0 for OpenTelemetry API. Retain applicable copyright, license and notice files if redistributing artifacts. Review pip’s vendored notices and bundled Rust components in both native wheels before redistribution.

## Operator commands

### A1-F02 and A1-F03 — bounded acquisition and exact inventory

Before Gate 1, bind `LOCK_DIR` to the three independently reviewed lock files and retain a trusted read-only copy. The verifier below pins the three candidate lock-file digests. The approval record must independently confirm those values for this commit. Save this reviewed code as `verify-a1.py` on the authorized host and set `VERIFY_A1` to its absolute path. Use a private staging workspace with no concurrent writers. Keep the evidence directory as a sibling of the wheelhouse.

```python
import hashlib
import re
import stat
import sys
from pathlib import Path

LOCK_HASHES = {
    "bootstrap": "031db75f2cc3eb42517e4d45b5df318051d220b5698fe69c6379652a6c4572e6",
    "runtime": "2239f99dff2f6bb73aecb57b6b0278d5da20b3a989746284a04f5a6c4474bca6",
    "dev": "37abec7065dc6c1f1c17a30fd28ff9f3ac46636a7744a0a1cb76693bef073c78",
}
WHEEL_URL = re.compile(r"https://files\.pythonhosted\.org/packages/"
                       r"[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{60}/"
                       r"([A-Za-z0-9_.+-]+\.whl)")
PIN = re.compile(r"([A-Za-z0-9_.-]+)==[A-Za-z0-9_.+!-]+ --hash=sha256:([0-9a-f]{64})")


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_lock(directory, profile, count):
    path = directory / (profile + ".lock")
    contents = path.read_bytes()
    if hashlib.sha256(contents).hexdigest() != LOCK_HASHES[profile]:
        raise SystemExit(f"{path}: lock digest mismatch")
    entries = {}
    pending = None
    for line in contents.decode("ascii").splitlines():
        if not line or line.startswith("# ") and not line.startswith("# https://"):
            continue
        if line.startswith("# https://"):
            url = line[2:]
            match = WHEEL_URL.fullmatch(url)
            if pending is not None or match is None:
                raise SystemExit(f"{path}: invalid wheel URL sequence")
            pending = (match[1], url)
            continue
        match = PIN.fullmatch(line)
        if pending is None or match is None:
            raise SystemExit(f"{path}: pin must follow its wheel URL")
        name = re.sub(r"[-_.]+", "-", match[1]).lower()
        if name in entries:
            raise SystemExit(f"{path}: duplicate project {name}")
        entries[name] = (*pending, match[2])
        pending = None
    if pending is not None or len(entries) != count:
        raise SystemExit(f"{path}: expected {count} complete wheel entries")
    return entries


def expected_wheels(directory):
    bootstrap = read_lock(directory, "bootstrap", 1)
    runtime = read_lock(directory, "runtime", 11)
    dev = read_lock(directory, "dev", 16)
    if set(bootstrap) != {"pip"} or "pip" in dev:
        raise SystemExit("pip must appear only in the bootstrap lock")
    if any(dev.get(name) != entry for name, entry in runtime.items()):
        raise SystemExit("development lock differs from the runtime subset")
    expected = {filename: (url, digest) for filename, url, digest
                in (*bootstrap.values(), *dev.values())}
    if len(expected) != 17:
        raise SystemExit("expected exactly 17 unique wheel filenames")
    return expected


def verify_wheelhouse(wheelhouse, expected):
    if not stat.S_ISDIR(wheelhouse.lstat().st_mode):
        raise SystemExit("wheelhouse must be a directory, not a symlink")
    paths = {path.name: path for path in wheelhouse.iterdir()}
    if paths.keys() != expected.keys():
        raise SystemExit(f"missing: {sorted(expected.keys() - paths.keys())}; "
                         f"unexpected: {sorted(paths.keys() - expected.keys())}")
    for name, path in sorted(paths.items()):
        metadata = path.lstat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise SystemExit(f"{name}: expected a regular, non-linked file")
        digest = file_hash(path)
        if digest != expected[name][1]:
            raise SystemExit(f"{name}: wheel digest mismatch")
        print(f"{digest}\t{metadata.st_size}\t{name}")


if __name__ == "__main__":
    expected = expected_wheels(Path(sys.argv[1]))
    if len(sys.argv) == 2:
        for name, (url, digest) in sorted(expected.items()):
            print(f"{digest}\t{name}\t{url}")
    elif len(sys.argv) == 3:
        verify_wheelhouse(Path(sys.argv[2]), expected)
    else:
        raise SystemExit("usage: verify-a1.py LOCK_DIR [WHEELHOUSE]")
```

Fetch the 17 exact HTTPS URLs with no redirects. Each connection has 10 seconds, each attempt has 30 seconds, and curl may retry at most twice for transient failures. Its retry timer is 65 seconds. The outer deadline allows 95 seconds per wheel, with forced termination after a further 5 seconds. Require HTTP 200 and the reviewed digest before renaming a partial file. On failure, retain diagnostics outside the wheelhouse and use a fresh staging directory for any approved rerun.

```bash
set -euo pipefail
: "${LOCK_DIR:?Set an absolute path to the independently reviewed locks}"
: "${VERIFY_A1:?Set an absolute path to the reviewed verify-a1.py}"
: "${WHEELHOUSE:?Set an absolute path for a new wheelhouse}"
: "${EVIDENCE_DIR:?Set an absolute path for a new sibling evidence directory}"
umask 077
mkdir -- "$WHEELHOUSE" "$EVIDENCE_DIR"
python3 -I -B "$VERIFY_A1" "$LOCK_DIR" > "$EVIDENCE_DIR/wheel-sources.tsv"

while IFS=$'\t' read -r digest wheel url; do
  partial="$WHEELHOUSE/$wheel.part"
  status=$(timeout --kill-after=5s 95s curl --disable --fail \
    --silent --show-error --proto '=https' --connect-timeout 10 \
    --max-time 30 --retry 2 --retry-max-time 65 \
    --output "$partial" --write-out '%{http_code}' "$url")
  [[ "$status" == 200 ]]
  printf '%s  %s\n' "$digest" "$wheel.part" |
    (cd -- "$WHEELHOUSE" && sha256sum --strict --check -)
  mv -- "$partial" "$WHEELHOUSE/$wheel"
done < "$EVIDENCE_DIR/wheel-sources.tsv"

python3 -I -B "$VERIFY_A1" "$LOCK_DIR" "$WHEELHOUSE" \
  > "$EVIDENCE_DIR/verified-wheels.tsv"
```

Run the same verifier from the trusted lock copy on the receiving host after transfer and again at the installation gate. It enumerates hidden entries, rejects extra or missing filenames and refuses links and other non-regular files. Compare the filename, byte count and SHA-256 evidence from both hosts. Keep audit logs, manifests, provenance bundles and abandoned partial downloads outside the accepted wheelhouse.

### A1-F04 — approved audit and attestation tooling

Local discovery found neither `pip-audit` nor `pypi-attestations` on PATH, in the matching distro package inventory, or in system Python package metadata. Availability and provenance on the acquisition host remain unverified. Gate 1 stays on hold until the maintainer approves evidence for both tools on that host.

For each tool, record its upstream project, exact version, absolute executable path, installation source and authenticated release or distribution evidence. For a Python entry point, also record the interpreter and the provenance-verified tool environment. Bind the approved tool to verified package or binary digests and retain its version output. Use a pre-provisioned trusted tool environment. Any tool provisioning requires a separate decision. The candidate tools are PyPA `pip-audit` and PyPI’s PEP 740 verifier `pypi-attestations`. [pip-audit upstream](https://github.com/pypa/pip-audit) · [PyPI attestation verification guidance](https://docs.pypi.org/attestations/consuming-attestations/)

After Gate 1, use the approved auditor in requirements-only mode with dependency resolution and pip invocation disabled. Use both PyPI and OSV, and retain exact-version GitHub Advisory Database checks and the review of bundled components. Record the advisory sources, time, tool versions, machine-readable results, errors and decisions. A scanner failure or unresolved finding holds Gate 2.

```bash
set -euo pipefail
audit_failed=0
for service in pypi osv; do
  for lock in bootstrap runtime dev; do
    if "$APPROVED_PIP_AUDIT" --strict --require-hashes --no-deps --disable-pip \
      --vulnerability-service "$service" --format json \
      -r "$LOCK_DIR/$lock.lock" > "$EVIDENCE_DIR/audit-$service-$lock.json"; then
      result=0
    else
      result=$?
      audit_failed=1
    fi
    printf '%s\t%s\t%s\n' "$service" "$lock" "$result" >> "$EVIDENCE_DIR/audit-status.tsv"
  done
done
test "$audit_failed" -eq 0
```

Use the approved PEP 740 verifier to verify each available publisher attestation against the actual wheel bytes and independently recorded publisher repository and workflow identity. Preserve verifier version, trust roots or trust configuration, provenance bundle, expected identity, wheel digest and result. Review each of the five previously reported unattested wheels by exact digest under C-A02. A failed or mismatched attestation holds Gate 2. Compare any change in attestation coverage with the reviewed report.

### A1-F01 — bootstrap verification at execution

After explicit installation approval, use a new `TRIAL_ROOT` outside the checkout and the transferred wheelhouse in an offline, isolated trial environment. Keep the trusted locks and wheelhouse read-only to the trial user and prevent concurrent writers. The inventory verifier first checks the exact approved lock files and the transferred wheelhouse. Immediately before each first invocation of pip from the wheel, hash that exact file against the SHA-256 copied from the independently approved `bootstrap.lock`. The checksum command must succeed before Python runs.

```bash
set -euo pipefail
: "${TRIAL_ROOT:?Set an absolute path for a new trial directory}"
mkdir -- "$TRIAL_ROOT"
python3 -I -B "$VERIFY_A1" "$LOCK_DIR" "$WHEELHOUSE"
pip_wheel="$WHEELHOUSE/pip-26.3.1-py3-none-any.whl"

for profile in runtime dev; do
  env_dir="$TRIAL_ROOT/$profile"
  /usr/bin/python3.14 -I -B -m venv --without-pip "$env_dir"
  printf '%s  %s\n' \
    5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb \
    pip-26.3.1-py3-none-any.whl |
    (cd -- "$WHEELHOUSE" && sha256sum --strict --check -)
  env -i PATH=/usr/bin:/bin PIP_CONFIG_FILE=/dev/null \
    "$env_dir/bin/python" -I -B -c \
    'import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module("pip", run_name="__main__", alter_sys=True)' \
    "$pip_wheel" --isolated install --no-index --find-links "$WHEELHOUSE" \
    --require-hashes --only-binary=:all: -r "$LOCK_DIR/bootstrap.lock"
  env -i PATH=/usr/bin:/bin PIP_CONFIG_FILE=/dev/null \
    "$env_dir/bin/python" -I -B -m pip --isolated install \
    --no-index --find-links "$WHEELHOUSE" --require-hashes \
    --only-binary=:all: -r "$LOCK_DIR/$profile.lock"
  "$env_dir/bin/python" -I -B -m pip check
  "$env_dir/bin/python" -I -B -m pip list --format=json
  "$env_dir/bin/python" -I -B -c 'import sqlite3; print(sqlite3.sqlite_version)'
done
```

## Architecture refinements

| Finding | Proposed refinement |
|---|---|
| C-A01 | Independently hash each acquired and transferred wheel against the reviewed lock. Record exact filenames, byte counts and digests. |
| C-A02 | Require Debbie’s review and Nigel’s recorded decision for each unattested digest. Record source tag, publisher and build evidence, and remaining uncertainty. |
| C-A03 | Classify validated historical requests before worker submission. Bound the expensive queue separately, reserve ordinary capacity and count waiting against the existing deadline. Release the worker permit after reader cleanup. |
| C-A04 | Enforce limits on path and query bytes, parameter count, headers and bodies before expensive parsing. Test duplicates, repeated metric parameters and multibyte lengths. |
| C-A05 | Map capacity exhaustion to `503 source_unavailable` and deadline expiry to `503 query_timeout`. Preserve `422 query_limit` for query and response bounds and `429 rate_limited` for a distinct rate limit. |
| C-A06 | Exercise ASGI lifespan, chunked request delivery, response ordering, disconnects and exception propagation. Verify worker and reader cleanup after cancellation. |

## Verification and gate

The existing query-engine suite passed 32 tests in 1.656 s with disposable synthetic fixtures. This baseline run did not use the proposed packages. FastAPI app construction, synthetic cookie handling, repeated parameters, strict validation, exact integer string serialization, UTF-8 response sizing, AnyIO worker behavior, exception handling, cancellation, Draft 2020-12 validation and reader integration await the approved trial.

HEAD remains `47e2c65b351cae5d5a90a2a9f34c08e63ec13cd8`. The worktree contains three new untracked locks, with 93 insertions and zero deletions. Whitespace checks passed. No tracked files, collector requirements, query-engine `pyproject.toml` or production resources were changed. Phase 01C-B remains locked pending Debbie’s review and Nigel’s explicit acceptance.

### A1 amendment verification and independent review

Local Git status at amendment completion was `## main...origin/main` with no staged, unstaged or untracked entries. Local `HEAD` and the recorded `origin/main` both resolved to `ca102e07fbd7b301778d01667b879727911f3187`. `git diff --check` and `git diff --cached --check` exited successfully. No application or lockfile changes were made.

**Independent review requested from Debbie.** Review the three candidate files pinned to the commit below. Confirm the lock-file SHA-256 values, exact pins, wheel filenames, PyPI URLs and artifact digests. Check runtime and development closure, target wheel tags, the 17-wheel inventory, and the amended A1-F01 through A1-F04 controls. Record any discrepancies and the independent decision before Nigel authorizes acquisition. The hashes in this table identify the lock files themselves.

| Candidate at `ca102e0` | SHA-256 of lock file |
|---|---|
| [bootstrap.lock](https://github.com/nigeyuk/vox-observatory/blob/ca102e07fbd7b301778d01667b879727911f3187/web/api/requirements/bootstrap.lock) | `031db75f2cc3eb42517e4d45b5df318051d220b5698fe69c6379652a6c4572e6` |
| [runtime.lock](https://github.com/nigeyuk/vox-observatory/blob/ca102e07fbd7b301778d01667b879727911f3187/web/api/requirements/runtime.lock) | `2239f99dff2f6bb73aecb57b6b0278d5da20b3a989746284a04f5a6c4474bca6` |
| [dev.lock](https://github.com/nigeyuk/vox-observatory/blob/ca102e07fbd7b301778d01667b879727911f3187/web/api/requirements/dev.lock) | `37abec7065dc6c1f1c17a30fd28ff9f3ac46636a7744a0a1cb76693bef073c78` |

The local verifier parsed the three committed locks and confirmed 17 unique wheels and the bootstrap digest. Synthetic fixtures passed for the expected inventory and failed for extra hidden files, partial files, missing files, directories, symlinks, altered wheel bytes and altered lock bytes. `bash -n` checked the operator commands. Network transfer, real artifact contents, auditor and verifier operation on the acquisition host, and the compatibility trial remain unverified.

**Gate 1 — acquisition.** Debbie records the candidate lock review. Nigel separately approves the exact lock snapshot, verification toolchain, acquisition host and permitted network sources. Only then may that host acquire and verify artifacts as data. Keep acquisition evidence and approval records outside the wheelhouse.

**Gate 2 — installation and trial.** After verification and transfer, record Debbie’s independent review of the evidence and Nigel’s explicit installation approval for the exact artifact set and trial scope. Close any attestation exceptions before running the offline trial. Phase 01C-B remains unauthorized.

## Published wheel manifest

This combines the bootstrap and development locks. Runtime is the verified subset listed above.

```text
# Phase 01C-A1 candidate. Bootstrap installer only.
# Target: CPython 3.14.4 (GIL enabled), Linux x86_64, glibc >= 2.17.
# Published PyPI hashes. Artifact verification and trial approval are pending.

# https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl
pip==26.3.1 --hash=sha256:5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb
# Phase 01C-A1 candidate. Complete development closure including all runtime pins.
# Target: CPython 3.14.4 (GIL enabled), Linux x86_64, glibc >= 2.17.
# Published PyPI hashes. Artifact verification and trial approval are pending.

# https://files.pythonhosted.org/packages/5e/b1/9530d6bee606979d54501adcc767d958a38929827f11a524b0d93429d2ad/annotated_doc-0.0.7-py3-none-any.whl
annotated-doc==0.0.7 --hash=sha256:6bc31bbbec6dfaaedc1676dbc11dbda96fe22a2b5c400e9ebad113fec44a9dc6

# https://files.pythonhosted.org/packages/99/91/8acff4f5e50511b911bbccb72b8628a49c68ce14148cd9f6431094859a90/annotated_types-0.8.0-py3-none-any.whl
annotated-types==0.8.0 --hash=sha256:f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0

# https://files.pythonhosted.org/packages/a9/16/7757fb84c819accc7d7e9af5291b261e4abb8627ee040f99e7d35ef2457a/anyio-4.16.0-py3-none-any.whl
anyio==4.16.0 --hash=sha256:c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026

# https://files.pythonhosted.org/packages/64/b4/17d4b0b2a2dc85a6df63d1157e028ed19f90d4cd97c36717afef2bc2f395/attrs-26.1.0-py3-none-any.whl
attrs==26.1.0 --hash=sha256:c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309

# https://files.pythonhosted.org/packages/47/8b/384714796410f3b953ecd5487ba70d0df8ee5dd9021dd9165e598f962e16/fastapi-0.165.2-py3-none-any.whl
fastapi==0.165.2 --hash=sha256:152bb705f68001b485d84082cd542b33629515ec6c17038e4bc868581de8a8c1

# https://files.pythonhosted.org/packages/1a/b2/3b613e8a32f9de30d202ae40031f4946248eb716797a3ecb4fc9d9610ef5/idna-3.21-py3-none-any.whl
idna==3.21 --hash=sha256:387ab0bbea1ee7a196ea5b24eb007bad0242cc3127fe96713939942bc9e720d7

# https://files.pythonhosted.org/packages/69/90/f63fb5873511e014207a475e2bb4e8b2e570d655b00ac19a9a0ca0a385ee/jsonschema-4.26.0-py3-none-any.whl
jsonschema==4.26.0 --hash=sha256:d489f15263b8d200f8387e64b4c3a75f06629559fb73deb8fdfb525f2dab50ce

# https://files.pythonhosted.org/packages/41/45/1a4ed80516f02155c51f51e8cedb3c1902296743db0bbc66608a0db2814f/jsonschema_specifications-2025.9.1-py3-none-any.whl
jsonschema-specifications==2025.9.1 --hash=sha256:98802fee3a11ee76ecaca44429fda8a41bff98b00a0f2838151b113f210cc6fe

# https://files.pythonhosted.org/packages/f1/f0/20152aa78eaed1f3546b5ab5694084370244c562f930f74c4ad8a31170dd/opentelemetry_api-1.46.1-py3-none-any.whl
opentelemetry-api==1.46.1 --hash=sha256:d1250d198381c8e55dc42239e073a9c413cd4149281419971ab766f9e8e2e4b5

# https://files.pythonhosted.org/packages/8a/8c/824a686c4ba815ddb0722f9e66272088bccd4e1ae1d2f7015375e4a4fc7f/pydantic-2.14.4-py3-none-any.whl
pydantic==2.14.4 --hash=sha256:653a2ad9f6d8858529c77c72717d0ea991d6c6837fe683246b2f4b2bbfc3fadc

# https://files.pythonhosted.org/packages/79/e3/df03dc4e10c460d37dad8921ec9c6f177bc33d4f2da808d5ae4d8f11acfe/pydantic_core-2.50.5-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl
pydantic-core==2.50.5 --hash=sha256:88b543705849d0c59343f97c38296dbf59eb7b3c9565bd4fe1ed638ba38da5ed

# https://files.pythonhosted.org/packages/2c/58/ca301544e1fa93ed4f80d724bf5b194f6e4b945841c5bfd555878eea9fcb/referencing-0.37.0-py3-none-any.whl
referencing==0.37.0 --hash=sha256:381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231

# https://files.pythonhosted.org/packages/22/9d/d08a1128ab199b2f0cf25bfeb0639bd05119fff4b7c47bec24ef9a8ec23f/rpds_py-2026.9.1-cp314-cp314-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
rpds-py==2026.9.1 --hash=sha256:eac2f5dbafd585dfe31f86a23ebf0d3ba480a9d49ebc87947267b5608d4ea0cd

# https://files.pythonhosted.org/packages/88/2e/947cfe02def9371c07cd5bf5b6b61c829e9aecb9904db02a66cfafbc1eec/starlette-1.10.0-py3-none-any.whl
starlette==1.10.0 --hash=sha256:478c0ab3b4ced6e82719849c118fa406f0278a3499c1a898cd15cd31bdc38ce4

# https://files.pythonhosted.org/packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl
typing-extensions==4.16.0 --hash=sha256:481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8

# https://files.pythonhosted.org/packages/de/0c/ea2544850a7c135e15033a5c7a8e7211136184b7ae63e2239d557c2b3019/typing_inspection-0.4.5-py3-none-any.whl
typing-inspection==0.4.5 --hash=sha256:bc210535442b39e1bf2805e0c7a17dfd6a4ace760c84c7f7d16245d23a6b1c39
```
