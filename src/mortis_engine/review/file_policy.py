"""Server-owned review and graph exclusions. Security scanners use their own policy."""

import re
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

VERSION = 3
EXCLUDED_DIRS = {
    ".git", ".agents", ".claude", ".codex", ".cursor", ".aws", ".ssh", ".azure", ".kube",
    "node_modules", "vendor", "dist", "build", "target", ".venv", "venv", "__pycache__", "coverage", "generated",
    ".next", ".nuxt", ".cache", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".turbo",
}
EXTENSIONS = (
    "png jpeg jpg gif webp avif bmp ico tiff tif heic heif svg "
    "mp3 wav ogg flac aac m4a mp4 webm mov avi mkv mpeg mpg "
    "woff woff2 ttf otf eot zip tar gz tgz bz2 xz 7z rar pdf doc docx xls xlsx ppt pptx "
    "wasm node so dylib dll exe o obj a lib class jar pyc pyo pem key p12 pfx lock"
).split()
KEY_SUFFIXES = {"pem", "key", "p12", "pfx"}
# Backup, editor, template and text-export suffixes that can follow a key extension, e.g. server.key.bak.
COPY_SUFFIXES = {"bak", "backup", "old", "orig", "save", "sav", "tmp", "temp", "swp", "swo", "copy",
                 "in", "txt", "dist", "example", "sample", "template", "tpl"}
# Matched per directory name in excluded(), because fnmatch "*" also matches "/".
REVIEW_TOOL_DIR = ".*review"
NAMES = {
    "agents.md", "claude.md", "gemini.md", ".mcp.json", "copilot-instructions.md",
    "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "bun.lockb", "yarn.lock",
    "pipfile.lock", "poetry.lock", "uv.lock", "cargo.lock", "composer.lock", "gemfile.lock",
    "go.sum", "packages.lock.json", "packages-lock.json",
}
MANDATORY = sorted({
    *(f"**/*.{ext}" for ext in EXTENSIONS), *(f"**/{name}" for name in NAMES),
    *(f"**/{name}/**" for name in EXCLUDED_DIRS),
    f"**/{REVIEW_TOOL_DIR}/**", "**/*.map", "**/*.min.js", "**/*.min.css", "**/.env*", "**/.env*/**",
    *(pattern for word in ("secret", "credential", "password", "privatekey", "private-key", "private_key")
      for pattern in (f"**/*{word}*", f"**/*{word}*/**")),
})
PATH_PATTERNS = [pattern for pattern in MANDATORY if pattern != f"**/{REVIEW_TOOL_DIR}/**"]
# Review text scope is independent of the structural parser's capabilities.
TEXT_CONTEXT = [f"**/*.{ext}" for ext in "md markdown mdx rst txt adoc json yaml yml toml sql html css astro".split()]


def patterns(value=""):
    if not isinstance(value, str) or len(value) > 4000:
        raise ValueError("Additional file exclusions must be at most 4,000 characters.")
    result = sorted({p.strip() for p in re.split(r"[,\n]", value) if p.strip()})
    if any(p.startswith("!") for p in result):
        raise ValueError("Additional file exclusions only remove files; inclusion overrides are not allowed.")
    return result


def policy(settings):
    return {"version": VERSION, "exclusions": patterns(settings.get("exclusions", ""))}


def matches(path, pattern):
    return (fnmatchcase(path, pattern) or (pattern.startswith("**/") and fnmatchcase(path, pattern[3:]))
            or path.startswith(pattern.rstrip("/") + "/"))


def template_source_path(path):
    while path.lower().endswith(".in"):
        path = path[:-3]
    return path


def key_file(name):
    """Key extension as the last suffix, or followed only by copy, numbered or "~" suffixes."""
    suffixes = [part for part in name.lower().rstrip("~#").split(".")[1:] if part]
    while suffixes and (suffixes[-1] in COPY_SUFFIXES or suffixes[-1].isdigit()):
        suffixes.pop()
    return bool(suffixes) and suffixes[-1] in KEY_SUFFIXES


def excluded(path, rules=None):
    parts = PurePosixPath(path).parts
    if (not parts or path.startswith("/") or PurePosixPath(path).as_posix() != path or "\\" in path
        or ".." in parts or any(ord(c) < 32 or ord(c) == 127 for c in path)):
        return True
    return (key_file(parts[-1])
            or any(fnmatchcase(part.lower(), REVIEW_TOOL_DIR) for part in parts[:-1])
            or any(matches(value.lower(), pattern) for value in (path, template_source_path(path))
                for pattern in PATH_PATTERNS)
            or any(matches(path, pattern) for pattern in (rules or {}).get("exclusions", [])))
