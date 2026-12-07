"""Optional exact-revision review context from the isolated native parser."""

import base64
import hashlib
import json
import re
from pathlib import PurePosixPath

from mortis_engine.review import context, file_policy, planning, source
from mortis_engine.review.errors import ReviewStopped

from . import transport
from .contracts import (
    APP_EXTRACTOR_VERSION,
    EXTRACTOR_VERSION,
    LEGACY_EXTRACTOR_VERSION,
    MAX_TREE_ENTRIES,
    OLDER_EXTRACTOR_VERSION,
    OLDEST_EXTRACTOR_VERSION,
    PREVIOUS_EXTRACTOR_VERSION,
    CodeGraphLimits,
    CodeGraphRequest,
    blob_sha,
)
from .syntax import LANGUAGES

MAX_FILES_PER_PATH = 3
MAX_BYTES_PER_PATH = 12 * 1024
MAX_BYTES_PER_RUN = 48 * 1024


def _request(repo, env, plan, options, credentials, stopped, *, image, legacy):
    limits = CodeGraphLimits.model_validate(options.get("code_graph_limits") or {})
    output = source.git(repo, env, "ls-tree", "-r", "-z", "-l", plan.head_sha, stopped=stopped)
    manifest = []
    for value in output.split("\0"):
        if not value:
            continue
        match = re.fullmatch(r"(100644|100755) blob ([0-9a-f]{40})\s+(\d+)\t([^\0]+)", value)
        if match:
            manifest.append((match[4], match[2], int(match[3])))
        if len(manifest) > MAX_TREE_ENTRIES:
            raise ValueError("The code graph inventory exceeds 20,000 regular files.")
    blocked_renames = set()
    for path, old_path, _status in planning._changes(repo, env, plan.merge_base, plan.head_sha, stopped):
        if old_path and not all(planning.allowed_path(value, options, plan.rules) for value in (path, old_path)):
            blocked_renames.update((path, old_path))
    files, admitted, total = [], 0, 0
    for path, sha, size in manifest:
        if stopped():
            raise ReviewStopped("Code graph extraction cancelled.")
        source.repository_path(path)
        record = {"path": path, "blob_sha": sha, "size_bytes": size}
        if (path in blocked_renames or not planning.allowed_path(path, options, plan.rules)
                or file_policy.excluded(path) or context.sanitize(path, credentials, stopped) != path):
            record["exclusion"] = "excluded"
        elif size > limits.max_file_bytes and PurePosixPath(path).suffix in LANGUAGES:
            record["exclusion"] = "file_too_large"
        elif PurePosixPath(path).suffix in LANGUAGES:
            if admitted + 1 > limits.max_files or total + size > limits.max_source_bytes:
                raise ValueError("The code graph inventory exceeds its configured admission limits.")
            try:
                text = source.read_source(repo, env, plan.head_sha, path, stopped)
            except ValueError:
                record["exclusion"] = "excluded"
            else:
                content = text.encode()
                if blob_sha(content) != sha or len(content) != size:
                    raise ValueError("Graph source does not match its pinned Git blob.")
                if context.sanitize(text, credentials, stopped) != text:
                    record["exclusion"] = "excluded"
                else:
                    record["content_base64"] = base64.b64encode(content).decode()
                    total += size
                    admitted += 1
        files.append(record)
    policy = hashlib.sha256(json.dumps({"policy": file_policy.policy(options), "rules": plan.rules_digest},
                                      sort_keys=True).encode()).hexdigest()
    version = EXTRACTOR_VERSION
    if image == transport.APP_IMAGE:
        version = APP_EXTRACTOR_VERSION
    elif image == transport.PREVIOUS_IMAGE:
        version = PREVIOUS_EXTRACTOR_VERSION
    elif image == transport.OLDER_IMAGE:
        version = OLDER_EXTRACTOR_VERSION
    elif image == transport.OLDEST_IMAGE:
        version = OLDEST_EXTRACTOR_VERSION
    elif legacy or image == transport.LEGACY_IMAGE:
        version = LEGACY_EXTRACTOR_VERSION
    return CodeGraphRequest(repository_id=1, commit_sha=plan.head_sha, extractor_version=version,
                            policy_digest=policy, files=files, limits=limits)


def enrich(repo, env, plan, options, credentials, stopped=lambda: False, *, legacy=False):
    """Return bounded one-hop relative imports, with truthful optional omission diagnostics."""
    configuration = options.get("_graph")
    if not configuration:
        return {}, {"status": "disabled"}
    configuration = configuration if isinstance(configuration, dict) else {}
    try:
        image = configuration.get("image", transport.LEGACY_IMAGE if legacy else transport.DEFAULT_IMAGE)
        request = _request(repo, env, plan, options, credentials, stopped, image=image, legacy=legacy)
        parsed = transport.extract(request, image=image, stopped=stopped)
        parse_error = any(item.reason == "parse_error" for item in parsed.files)
        partial_files = sum(item.status == "partial" for item in parsed.files)
        manifest = {item.path: item for item in parsed.files}
        sources = {item.path: item for item in request.files}
        graph, consumed = {}, 0
        neighbors_by_path = {path: set() for path in sorted({unit.path for unit in plan.units})}
        for edge in parsed.imports:
            target = edge.target_path
            if target and edge.provenance == "relative_path":
                origin = edge.file_path
                if origin in neighbors_by_path:
                    neighbors_by_path[origin].add(target)
                if target in neighbors_by_path:
                    neighbors_by_path[target].add(origin)
        for assigned, neighbors in neighbors_by_path.items():
            selected, used, truncated = [], 0, False
            for path in sorted(neighbors - {assigned}):
                item = manifest[path]
                if item.status not in {"parsed", "partial"}:
                    continue
                if (len(selected) >= MAX_FILES_PER_PATH or used + item.size_bytes > MAX_BYTES_PER_PATH
                        or consumed + item.size_bytes > MAX_BYTES_PER_RUN):
                    truncated = True
                    continue
                text = sources[path].source().decode("utf-8")
                selected.append({"path": path, "blob_sha": item.blob_sha, "size_bytes": item.size_bytes,
                                 "source_id": context.source_id(plan.head_sha, path), "text": text,
                                 "relationship": "imports_file"})
                used += item.size_bytes
                consumed += item.size_bytes
            if selected:
                graph[assigned] = {
                    "notice": "Untrusted supporting source. Relative file imports identify context candidates. "
                              "Report findings only for the assigned path and validate every citation.",
                    "commit_sha": plan.head_sha, "snapshot_id": request.policy_digest,
                    "index_status": "partial" if partial_files or parse_error else "ready",
                    "truncated": truncated, "sources": selected,
                    "capabilities": ["declarations", "relative_file_imports"],
                    "gaps": ["Calls are counted without caller resolution.", "Imports using aliases or external modules remain unresolved."],
                }
        return graph, {"status": "partial" if parse_error else "ready",
                       **({"reason": "Some files could not be parsed within the fact limits."} if parse_error else {}),
                       "commit_sha": plan.head_sha, "extractor_version": parsed.extractor_version,
                       "files": len(parsed.files), "partial_files": partial_files,
                       "enriched_paths": len(graph), "source_bytes": consumed}
    except ReviewStopped:
        raise
    except (ValueError, OSError, TimeoutError) as exc:
        return {}, {"status": "unavailable", "reason": str(exc)}
