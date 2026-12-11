"""Server-owned review and graph exclusions. Security scanners use their own policy."""

import re
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

VERSION = 4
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
# A key suffix part also matches variants such as "key~", "key1" or "key_old", but not "keyboard".
KEY_PART = re.compile(rf"(?:{'|'.join(sorted(KEY_SUFFIXES))})(?![a-z])")
# Copies of secret files that have no usual extension, such as "id_rsa_backup", ".netrc.bak" or "prod.env~".
SECRET_COPY = re.compile(r"(?:(?<![a-z0-9])(?:id_(?:rsa|dsa|ecdsa|ed25519)|netrc|npmrc|pypirc|pgpass|htpasswd)|\.env)(?![a-z])")
# Program source extensions that may end a name with a key part (api.key.ts). Data and text formats are left out.
SOURCE_SUFFIXES = set((
    "py pyi js jsx ts tsx mjs cjs java kt kts scala groovy go rs rb php swift c h cpp cc cxx hpp hxx cs "
    "vb fs m mm sh bash zsh ps1 lua pl pm ex exs erl dart vue svelte astro"
).split())
# Matched per directory name in excluded(), because fnmatch "*" also matches "/".
REVIEW_TOOL_DIR = ".*review"
NAMES = {
    "agents.md", "claude.md", "gemini.md", ".mcp.json", "copilot-instructions.md",
    "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "bun.lockb", "yarn.lock",
    "pipfile.lock", "poetry.lock", "uv.lock", "cargo.lock", "composer.lock", "gemfile.lock",
    "go.sum", "packages.lock.json", "packages-lock.json",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".netrc", ".npmrc", ".pypirc", ".pgpass", ".htpasswd",
}
MANDATORY = sorted({
    *(f"**/*.{ext}" for ext in EXTENSIONS), *(f"**/{name}" for name in NAMES),
    *(f"**/{name}/**" for name in EXCLUDED_DIRS),
    f"**/{REVIEW_TOOL_DIR}/**", "**/*.map", "**/*.min.js", "**/*.min.css", "**/.env*", "**/.env*/**", "**/*.env", "**/*.env/**",
    *(pattern for word in ("secret", "credential", "password", "privatekey", "private-key", "private_key")
      for pattern in (f"**/*{word}*", f"**/*{word}*/**")),
})
PATH_PATTERNS = [pattern for pattern in MANDATORY if pattern != f"**/{REVIEW_TOOL_DIR}/**"]
# Review text scope is independent of the structural parser's capabilities.
TEXT_CONTEXT = [f"**/*.{ext}" for ext in "md markdown mdx rst txt adoc json yaml yml toml sql html css astro".split()]


SOURCE_PATTERN_CHARS = 4000
# A host joins organization and repository patterns. Only such merged values use this bound.
MERGED_PATTERN_CHARS = 2 * SOURCE_PATTERN_CHARS + 1


def patterns(value="", *, limit=MERGED_PATTERN_CHARS):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"Additional file exclusions must be at most {limit:,} characters.")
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
    """Fail closed: a key or secret file copy is excluded unless a program source extension ends the name."""
    name = name.lower()
    suffixes = name.split(".")[1:]
    secret = SECRET_COPY.search(name) or any(KEY_PART.match(part) for part in suffixes)
    return bool(secret) and (not suffixes or suffixes[-1] not in SOURCE_SUFFIXES)


def additionally_excluded(path, rules=None):
    """True when the additional exclusions of the settings match the path."""
    return any(matches(path, pattern) for pattern in (rules or {}).get("exclusions", []))


def excluded(path, rules=None):
    parts = PurePosixPath(path).parts
    if (not parts or path.startswith("/") or PurePosixPath(path).as_posix() != path or "\\" in path
        or ".." in parts or any(ord(c) < 32 or ord(c) == 127 for c in path)):
        return True
    return (key_file(parts[-1])
            or any(fnmatchcase(part.lower(), REVIEW_TOOL_DIR) for part in parts[:-1])
            or any(matches(value.lower(), pattern) for value in (path, template_source_path(path))
                for pattern in PATH_PATTERNS)
            or additionally_excluded(path, rules))
