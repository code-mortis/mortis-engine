"""Deterministic read-only discovery context: nearest manifests, one-hop imports and test support.

Files are chosen from the pinned head tree and the changed files' text, never from model output, and
nothing is executed. They pass the same file policy as model-requested source and are redacted the same way.
"""

import ast
import re
from fnmatch import fnmatchcase
from functools import cache, lru_cache
from pathlib import PurePosixPath

from mortis_engine.code_graph.syntax import import_target, relative_target

from . import context, planning, source
from .errors import ReviewStopped

MAX_BYTES = 24 * 1024
MAX_PARSE_BYTES = 256 * 1024
RELATIONSHIPS = ("manifest", "imports_file", "test_support")
NOTICE = ("Untrusted supporting source selected without the model: nearest package manifests, one-hop "
          "relative imports and test support. Cite it as evidence; report findings only for assigned units.")
# One kind per entry; the nearest directory with a match wins and its first name in path order is used.
MANIFESTS = (("package.json",), ("pyproject.toml",), ("setup.cfg",), ("setup.py",), ("*.gemspec",),
             ("Gemfile",), ("Cargo.toml",), ("go.mod",), ("pom.xml",), ("build.gradle", "build.gradle.kts"),
             ("tsconfig.json",))
SUPPORT = {"conftest.py", "test_helper.rb", "spec_helper.rb", "rails_helper.rb", "setupTests.js",
           "setupTests.ts", "jest.setup.js", "jest.setup.ts", "vitest.setup.js", "vitest.setup.ts"}
TEST_DIRS = {"test", "tests", "spec", "specs", "__tests__"}
JS_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
# `\s*(?:\(\s*)?` stays linear on long whitespace runs, unlike `\s*\(?\s*`.
_JS_IMPORT = re.compile(r"""(?:\bfrom|\bimport|\brequire)\s*(?:\(\s*)?(["'])(\.{1,2}/[^"'\r\n]*)\1""")
_RUBY_REQUIRE = re.compile(r"""\brequire_relative\s*(?:\(\s*)?(["'])([^"'\r\n]+)\1""")
UNAVAILABLE = "unavailable"
# The selection above. A run without the marker is read as v1; unreleased builds before the marker selected
# slightly differently, so such a saved batch fails closed with a saved-input mismatch instead of resending.
POLICY = "context-package/v1"


def check_policy(options):
    """Raise for a saved selection marker this Engine does not know, so the run fails closed."""
    if options.get("_context_package_policy") not in {None, POLICY}:
        raise ValueError("The saved context package policy is unsupported.")


def _inventory(repo, env, sha, stopped):
    entries = {}
    for value in source.git(repo, env, "ls-tree", "-r", "-z", "-l", sha, stopped=stopped).split("\0"):
        match = re.fullmatch(r"(100644|100755) blob ([0-9a-f]{40})\s+(\d+)\t([^\0]+)", value)
        if match:
            entries[match[4]] = (match[2], int(match[3]))
    return entries


def _manifests(path, children):
    found = []
    for kind in MANIFESTS:
        directory = PurePosixPath(path).parent
        while True:
            key = "" if str(directory) == "." else str(directory)
            names = [name for name in children.get(key, ()) if any(fnmatchcase(name, item) for item in kind)]
            if names:
                found.append(f"{key}/{names[0]}" if key else names[0])
                break
            if not key:
                break
            directory = directory.parent
    return found


def _ruby_target(path, specifier, available):
    parts = list(PurePosixPath(path).parent.parts)
    for part in specifier.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    target = "/".join(parts)
    target = target if target.endswith(".rb") else target + ".rb"
    return target if target in available else None


def _imports(path, text, available):
    suffix = PurePosixPath(path).suffix
    found = set()
    if suffix in {".py", ".pyi"}:
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return found
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                module = node.module or ""
                for alias in node.names:
                    # `from . import name` may name a submodule; otherwise the module itself is the target.
                    nested = f"{module}.{alias.name}" if module else alias.name
                    target = (alias.name != "*" and relative_target(PurePosixPath(path), nested, available,
                                                                    python=True, level=node.level)
                              or relative_target(PurePosixPath(path), module, available, python=True,
                                                 level=node.level))
                    if target:
                        found.add(target)
    elif suffix in JS_SUFFIXES:
        for match in _JS_IMPORT.finditer(text):
            if target := import_target(path, match[2], "javascript", available):
                found.add(target)
    elif suffix == ".rb":
        for match in _RUBY_REQUIRE.finditer(text):
            if target := _ruby_target(path, match[2], available):
                found.add(target)
    return found


def _is_test(path):
    return (any(part.lower() in TEST_DIRS for part in PurePosixPath(path).parent.parts)
            or any(planning.rule_matches(path, pattern) for pattern in planning.DEFAULT_TEST_PATTERNS))


def _test_names(path):
    value = PurePosixPath(path)
    stem, suffix = value.stem, value.suffix
    if suffix == ".py":
        return {f"test_{stem}.py", f"{stem}_test.py"}
    if suffix in JS_SUFFIXES:
        return {f"{stem}.{kind}{ext}" for kind in ("test", "spec") for ext in (".js", ".jsx", ".ts", ".tsx")}
    if suffix == ".rb":
        return {f"{stem}_spec.rb", f"{stem}_test.rb"}
    if suffix == ".go":
        return {f"{stem}_test.go"}
    if suffix in {".java", ".kt"}:
        return {f"{stem}Test{suffix}", f"{stem}Tests{suffix}"}
    return set()


def _test_support(path, by_name, children):
    if _is_test(path):
        directory, found = PurePosixPath(path).parent, set()
        while True:
            key = "" if str(directory) == "." else str(directory)
            found.update(f"{key}/{name}" if key else name for name in children.get(key, ()) if name in SUPPORT)
            if not key:
                return found
            directory = directory.parent
    names = _test_names(path)
    matches = sorted(name for item in names for name in by_name.get(item, ()) if name != path)
    if not matches:
        return set()
    # shortcut: the closest directory wins among same-named tests; add a language resolver for monorepos.
    parent = PurePosixPath(path).parent.parts

    def shared(name):
        count = 0
        for left, right in zip(parent, PurePosixPath(name).parent.parts, strict=False):
            if left != right:
                break
            count += 1
        return count

    best = max(map(shared, matches))
    return {name for name in matches if shared(name) == best}


def builder(repo, env, plan, options, credentials, stopped):
    """Return `select(units, present)`, giving each batch its supporting files and any omission reason.

    The package is optional: a Git error, an oversized tree or an unreadable file leaves it out with the
    reason `unavailable` instead of failing the review. Cancellation and an expired deadline still stop it.
    """
    check_policy(options)
    if repo is None or env is None:
        # A host that prepares batches without the pinned repository gets no package, not a failed review.
        return lambda units, present: ([], UNAVAILABLE)

    def check():
        if stopped():
            raise ReviewStopped("Context package selection cancelled.")

    try:
        inventory = _inventory(repo, env, plan.head_sha, stopped)
        children, by_name = {}, {}
        for name in sorted(inventory):
            value = PurePosixPath(name)
            children.setdefault("" if str(value.parent) == "." else str(value.parent), []).append(value.name)
            by_name.setdefault(value.name, []).append(name)
        available = set(inventory)

        @cache
        def related(path):
            groups = {"manifest": set(_manifests(path, children)), "imports_file": set(),
                      "test_support": _test_support(path, by_name, children)}
            blob, size = inventory[path]
            if size <= MAX_PARSE_BYTES:
                try:
                    text = source.read_pinned_blob(repo, env, blob, size, stopped)
                except ReviewStopped:
                    raise
                except ValueError:
                    text = None  # binary or non-UTF-8 source has no imports to follow
                if text is not None:
                    groups["imports_file"] = _imports(path, text, available)
            return {key: frozenset(value - {path}) for key, value in groups.items()}

        names = set()
        for path in sorted({unit.path for unit in plan.units if not unit.caller_only and unit.path in inventory}):
            check()
            names.update(name for group in related(path).values() for name in group)
        allowed = planning.allowed_context(repo, env, plan.base_sha, plan.head_sha, sorted(names), options, stopped,
                                           rules=plan.rules) if names else set()
    except ReviewStopped:
        raise
    except (ValueError, OSError):
        stopped()  # Raises again for an expired deadline; any other failure only omits the package.
        return lambda units, present: ([], UNAVAILABLE)

    @lru_cache(maxsize=256)
    def read(path):
        if context.sanitize(path, credentials, stopped) != path:
            return None
        blob, size = inventory[path]
        try:
            text = source.read_pinned_blob(repo, env, blob, size, stopped)
        except ReviewStopped:
            raise
        except ValueError:
            return None
        return context.sanitize(text, credentials, stopped)

    def select(units, present):
        selected, used, seen = [], 0, set(present)
        paths = sorted({unit.path for unit in units if not unit.caller_only and unit.path in inventory})
        try:
            for relationship in RELATIONSHIPS:
                for path in sorted({name for changed in paths for name in related(changed)[relationship]}):
                    check()
                    if path in seen or path not in allowed:
                        continue
                    seen.add(path)
                    # A file that does not fit is skipped, so one large manifest does not crowd out the rest.
                    if used + inventory[path][1] > MAX_BYTES:
                        continue
                    text = read(path)
                    if not text or used + len(text.encode()) > MAX_BYTES:
                        continue  # an empty file has no line range to cite
                    used += len(text.encode())
                    selected.append({"path": path, "relationship": relationship,
                                     "source_id": context.source_id(plan.head_sha, path), "text": text})
        except ReviewStopped:
            raise
        except (ValueError, OSError):
            stopped()
            return [], UNAVAILABLE
        return selected, None

    return select
