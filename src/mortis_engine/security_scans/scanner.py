"""Run trusted Trivy with credential-free configuration and offline source analysis."""

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from mortis_engine.review.errors import ReviewStopped
from mortis_engine.security import digest

from .engine import normalize_trivy

VERSION = "0.77.0"
# A note about which vendor rated a severity; it says nothing about coverage.
# Matched from the line start, because Trivy writes repository file names into other warnings.
SEVERITY_NOTICE = re.compile(r"\S+\s+WARN\s+Using severities from other vendors for some vulnerabilities\.")


def state_directory():
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "mortis"
    if not root.is_absolute():
        raise ValueError("XDG_STATE_HOME must be an absolute directory.")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077
            or hasattr(os, "geteuid") and info.st_uid != os.geteuid()):
        raise ValueError("Mortis security state must be an owned private directory (chmod 700).")
    return root


_host_key = None


def use_identity_key(key):
    """Use the secret of a host for finding identities and redaction, in place of the local key file.

    A host with saved findings calls this once at startup: the identity of a secret finding depends on the key.
    """
    global _host_key
    if key is not None and (not isinstance(key, bytes) or len(key) < 32):
        raise ValueError("The identity key must be at least 32 bytes.")
    _host_key = key


def identity_key(*, create=True):
    if _host_key is not None:
        return _host_key
    root = state_directory()
    path = root / "security.key"
    # Publish a fully written key atomically so concurrent scans always read the same identity.
    if not path.exists() and create:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".security-key-") as candidate:
            candidate.write(os.urandom(32))
            candidate.flush()
            os.fsync(candidate.fileno())
            try:
                os.link(candidate.name, path)
            except FileExistsError:
                pass
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                    or hasattr(os, "geteuid") and info.st_uid != os.geteuid()):
                raise ValueError("Mortis security identity key must be an owned private regular file (chmod 600).")
            value = stream.read(33)
    except OSError as exc:
        raise ValueError("Mortis security identity key cannot be read safely.") from exc
    if len(value) != 32:
        raise ValueError("Mortis security identity key is invalid.")
    return value


def command(args, root, env, timeout, stopped):
    """Run a bounded child process. `timeout=None` leaves the limit to `stopped`."""
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        child = subprocess.Popen(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=errors, start_new_session=True)
        deadline = time.monotonic() + timeout if timeout is not None else float("inf")
        try:
            while child.poll() is None:
                if stopped():
                    raise ReviewStopped("Security scan cancelled.")
                if time.monotonic() >= deadline:
                    raise TimeoutError("Trivy reached its time limit.")
                if os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size > 64_000_000:
                    raise ValueError("Trivy output exceeds the 64 MB scanner limit.")
                try:
                    child.wait(timeout=0.05)
                except subprocess.TimeoutExpired:
                    pass
            if os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size > 64_000_000:
                raise ValueError("Trivy output exceeds the 64 MB scanner limit.")
            output.seek(0)
            errors.seek(0)
            return child.returncode, output.read(64_000_001).decode("utf-8"), errors.read(64_000_001).decode("utf-8")
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def offline_prefix():
    if sys.platform == "darwin" and Path("/usr/bin/sandbox-exec").is_file():
        return ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"]
    if sys.platform == "linux":
        return [sys.executable, str(Path(__file__).with_name("sandbox.py"))]
    raise ValueError("Offline Trivy isolation requires macOS sandbox-exec or Linux seccomp.")


def trivy(item, timeout=300, stopped=lambda: False, *, binary=None, version=VERSION, cache_dir=None, env=None,
          run=None):
    """Scan the snapshot with Trivy.

    A host supplies its own installation: the `binary`, its pinned `version`, a `cache_dir`, extra `env`
    entries (for example certificate paths) and the process runner `run`. `timeout=None` sets no time limit;
    `stopped` then ends the scan.
    """
    run = run or command
    if binary is None:
        binary = shutil.which("trivy", path=os.pathsep.join(
            part for part in os.environ.get("PATH", os.defpath).split(os.pathsep) if Path(part).is_absolute()))
    if binary is None:
        raise ValueError(f"Security scanning requires Trivy {version}. Install Trivy and add it to PATH.")
    # Children run in the snapshot, so a relative path must not resolve there.
    binary = str(Path(binary).absolute())
    original = getattr(item, "repository", None)
    if any(root is not None and Path(binary).resolve().is_relative_to(Path(root).resolve())
           for root in (original, item.root)):
        raise ValueError("Trivy must be installed outside the repository being scanned.")
    if cache_dir is None:
        cache = state_directory() / "trivy"
        cache.mkdir(mode=0o700, exist_ok=True)
    else:
        cache = Path(cache_dir).absolute()
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    if cache.is_symlink() or not cache.is_dir() or cache.stat().st_mode & 0o077:
        raise ValueError("Trivy cache must be a private directory (chmod 700).")
    # Host entries come before the absolute-only PATH, so they cannot replace it.
    env = {"LC_ALL": "C", **(env or {}), "PATH": os.pathsep.join(
               part for part in os.environ.get("PATH", os.defpath).split(os.pathsep) if Path(part).is_absolute()),
           "HOME": str(item.root), "TRIVY_DISABLE_TELEMETRY": "true", "TRIVY_SKIP_VERSION_CHECK": "true"}

    def budget(limit=None):
        """Seconds for one command: the preparation commands are capped, the main scan gets all of `timeout`."""
        if timeout is None or limit is None:
            return limit if timeout is None else timeout
        return min(timeout, limit)

    def bounded(duration):
        # Trivy stops itself after five minutes unless it is told the limit of this scan.
        nanoseconds = (1 << 63) - 1 if duration is None else max(1, int(duration * 1_000_000_000))
        return [*args, "--timeout", f"{nanoseconds}ns"]

    code, reported, _ = run([binary, "--version"], item.root, env, budget(10), stopped)
    if code or not re.search(rf"\b{re.escape(version)}\b", reported):
        raise ValueError(f"Security scanning requires Trivy {version}.")
    overrides = []
    for path in item.inventory:
        target = item.files / path
        original = target.read_text(encoding="utf-8")
        inert = re.sub(r"\b(?:trivy|tfsec):ignore", "cmort:ignore", original)
        if inert != original:
            target.write_text(inert, encoding="utf-8")
            item.inventory[path]["scanner_hash"] = digest(inert)
            overrides.append(path)
    trusted, ignores, secrets = (item.root / name for name in ("config.yaml", "ignore", "secrets.yaml"))
    trusted.write_text("{}\n")
    ignores.write_text("")
    secrets.write_text("skip-patterns: []\n")
    args = [binary, "fs", "--cache-dir", str(cache), "--config", str(trusted), "--disable-telemetry",
            "--skip-version-check", "--ignorefile", str(ignores), "--secret-config", str(secrets)]
    duration = budget(300)
    update, _, _ = run([*bounded(duration), "--download-db-only"], item.root, env, duration, stopped)
    metadata = {}
    try:
        metadata = json.loads((cache / "db/metadata.json").read_text())
        updated = datetime.fromisoformat(metadata["UpdatedAt"].replace("Z", "+00:00"))
        fresh = updated.utcoffset() is not None and 0 <= (datetime.now(UTC) - updated).total_seconds() <= 86400
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        fresh = False
    empty = item.root / "check-update"
    empty.mkdir()
    duration = budget(300)
    run([*bounded(duration), "--scanners", "misconfig", "--skip-db-update", "--offline-scan", str(empty)],
        item.root, env, duration, stopped)
    scanners = "vuln,misconfig,secret" if fresh else "misconfig,secret"
    duration = budget()
    code, output, errors = run([*offline_prefix(), *bounded(duration), "--scanners", scanners, "--format", "json",
        "--offline-scan", "--skip-check-update", "--skip-db-update", "--skip-java-db-update", "--list-all-pkgs",
        "--include-dev-deps", "--include-non-failures", "--parallel", "2", str(item.files)],
        item.root, env, duration, stopped)
    if code:
        raise ValueError("Trivy could not complete secret and configuration scanning. AI analysis was withheld.")
    try:
        data = json.loads(output)
        if not isinstance(data, dict) or data.get("SchemaVersion") != 2 or not isinstance(data.get("Results", []), list):
            raise ValueError("Unsupported Trivy report schema.")
        result = normalize_trivy(item, data)
    except ReviewStopped:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError("Trivy returned an unsupported security report. AI analysis was withheld.") from exc
    result["metadata"] = {"version": version, "database": metadata, "database_fresh": fresh,
        "database_update_succeeded": update == 0, "scanners": scanners.split(","), "offline": True,
        "network_isolation": "OS sandbox", "inline_suppressions_disabled": overrides,
        "secret_policy": "all built-in rules; no repository configuration"}
    if not fresh:
        result["problems"].append("Vulnerability database is missing or older than 24 hours.")
    if any(re.search(r"\b(?:WARN|ERROR|FATAL)\b", line) for line in errors.splitlines() if not SEVERITY_NOTICE.match(line)):
        result["problems"].append("Trivy reported a warning or analysis error; complete coverage is unestablished.")
    return result
