"""Shared internal helpers for secret/placeholder detection, path formatting, and exclusions."""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
    }
)

# High-confidence secret token signatures (constructed safely without literal sensitive tokens).
_AWS_KEY_PATTERN = r"\b" + "AK" + r"IA[0-9A-Z]{16}\b"
TOKEN_PATTERNS = (
    ("GitHub token", re.compile(r"\b(?:gh[pousr]|github_pat)_[A-Za-z0-9_]{20,}\b")),
    ("API secret key", re.compile(r"\bsk-(?:proj-|ant-api\d+-|svcacct-)?[A-Za-z0-9_-]{20,}\b")),
    ("AWS access key", re.compile(_AWS_KEY_PATTERN)),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
)

# Environment/template interpolation references (safe).
ENV_REF_RE = re.compile(
    r"^(?:\$\{[A-Za-z0-9_.:/-]+\}|\$[A-Za-z_][A-Za-z0-9_]*|\{\{[A-Za-z0-9_.:/-]+\}\})$"
)

# Obvious placeholder patterns.
PLACEHOLDER_RE = re.compile(
    r"^(?:"
    r"<[^>]{1,64}>|"
    r"\[[^\]]{1,64}\]|"
    r"(?:your|insert|enter|put|placeholder)[_-][a-z0-9_-]{1,48}|"
    r"(?:example|sample|dummy|fake|test)[_-]?(?:key|token|secret|password|value|placeholder)?|"
    r"(?:my)[_-](?:api[_-]?)?(?:key|token|secret|password)(?:[_-]here)?|"
    r"replace[_-]?me(?:[_-].*)?|"
    r"change[_-]?me(?:[_-].*)?|"
    r"todo(?:[_-].*)?|"
    r".*[_-]here|"
    r"none|null|empty|"
    r"[xX*._-]{3,}"
    r")$",
    re.IGNORECASE,
)

# Sensitive environment / header / markdown key patterns.
SENSITIVE_KEY_RE = re.compile(
    r"(?:^|_|-)(?:api[_-]?key|api[_-]?secret|access[_-]?key|secret[_-]?key|"
    r"secret|token|password|passwd|pwd|credential|credentials|private[_-]?key|"
    r"client[_-]?secret|auth[_-]?token|bearer|authorization|x-api-key)$"
    r"|^(?:api[_-]?key|api[_-]?secret|access[_-]?token|auth[_-]?token|"
    r"client[_-]?secret|private[_-]?key|password|passwd|secret|token|authorization|x-api-key)$",
    re.IGNORECASE,
)

NON_SECRET_KEY_HINTS = frozenset(
    {
        "PUBLIC_KEY",
        "KEY_NAME",
        "KEY_ID",
        "KEY_TYPE",
        "KEY_FORMAT",
        "TOKEN_LIMIT",
        "MAX_TOKENS",
        "AUTH_MODE",
        "AUTH_TYPE",
        "TOKEN_TYPE",
        "PASSWORD_MIN_LENGTH",
        "SECRET_NAME",
    }
)


def is_env_reference(value: str) -> bool:
    """Return True if value is a dynamic env/input interpolation like '${API_KEY}'."""
    stripped = value.strip()
    if not stripped:
        return False
    if ENV_REF_RE.match(stripped):
        return True
    # Also support 'Bearer ${TOKEN}' or 'Token $TOKEN'.
    if stripped.lower().startswith("bearer "):
        rest = stripped[7:].strip()
        return bool(ENV_REF_RE.match(rest))
    return False


def is_placeholder_value(value: str) -> bool:
    """Return True if value is empty or an explicit placeholder such as REPLACE_ME or <TOKEN>."""
    stripped = value.strip()
    if not stripped:
        return True
    if stripped.lower().startswith("bearer "):
        stripped = stripped[7:].strip()
        if not stripped:
            return True
    if PLACEHOLDER_RE.match(stripped):
        return True
    upper = stripped.upper()
    if upper.startswith(("YOUR_", "INSERT_", "ENTER_", "REPLACE_", "PLACEHOLDER_")):
        return True
    return False


def is_sensitive_key(key: str) -> bool:
    """Return True if key name likely holds a secret, password, token, or API key."""
    normalized = key.strip().upper().replace("-", "_")
    if normalized in NON_SECRET_KEY_HINTS:
        return False
    return bool(SENSITIVE_KEY_RE.search(key.strip()))


def match_known_token(value: str) -> Optional[str]:
    """Return matched token kind if value contains a high-confidence secret signature."""
    for label, pattern in TOKEN_PATTERNS:
        if pattern.search(value):
            return label
    return None


def display_path(path: Path, base_dir: Optional[Path] = None) -> str:
    """Format a path cleanly using forward slashes, relative to base_dir/cwd when possible."""
    resolved = path.resolve()
    roots: List[Path] = []
    if base_dir is not None:
        roots.append(base_dir.resolve())
    roots.append(Path.cwd().resolve())

    for root in roots:
        try:
            rel = resolved.relative_to(root)
            text = rel.as_posix()
            return text if text else "."
        except ValueError:
            continue
    return path.as_posix()


def normalize_rel_posix(path: Path, root: Path) -> str:
    """Return POSIX path relative to root if inside root, else resolved POSIX path."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def is_path_excluded(
    candidate: Path,
    excludes: Sequence[str],
    config_root: Path,
    explicit_targets: Sequence[Path] = (),
) -> bool:
    """Return True if candidate matches an exclude entry unless explicitly targeted."""
    if not excludes:
        return False

    cand_resolved = candidate.resolve()
    cand_rel = normalize_rel_posix(cand_resolved, config_root)

    for raw_pattern in excludes:
        pattern = raw_pattern.strip().replace("\\", "/").rstrip("/")
        if not pattern:
            continue

        # Check if an explicit CLI target directly points to/inside this excluded pattern.
        bypass = False
        pattern_path = (config_root / pattern).resolve()
        for target in explicit_targets:
            t_resolved = target.resolve()
            t_rel = normalize_rel_posix(t_resolved, config_root)
            if t_resolved == pattern_path or _is_relative_to(t_resolved, pattern_path):
                bypass = True
                break
            if fnmatch.fnmatch(t_rel, pattern):
                bypass = True
                break
        if bypass:
            continue

        if cand_resolved == pattern_path or _is_relative_to(cand_resolved, pattern_path):
            return True
        if fnmatch.fnmatch(cand_rel, pattern) or fnmatch.fnmatch(cand_resolved.name, pattern):
            return True
    return False


def _is_relative_to(path: Path, parent: Path) -> bool:
    """Python 3.9 compatible Path.is_relative_to."""
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def iter_walk_files(root: Path, skip_dirs: Iterable[str] = SKIP_DIRS) -> Iterable[Path]:
    """Walk directory tree yielding files while skipping excluded directories."""
    skip_set = set(skip_dirs)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_set)
        for fname in sorted(filenames):
            yield Path(dirpath) / fname
