"""Auditor and auto-discovery for Agent Skill (SKILL.md) files."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Sequence
from urllib.parse import unquote

from ._utils import (
    SKIP_DIRS,
    display_path,
    is_env_reference,
    is_path_excluded,
    is_placeholder_value,
    iter_walk_files,
    match_known_token,
)
from .frontmatter import parse_frontmatter
from .models import Diagnostic
from .rules import RULES

_SKILL_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_MAX_SKILL_NAME_LEN = 64
_MIN_DESC_LEN = 20
_MAX_DESC_LEN = 1024
_MAX_LINES = 500
_MAX_BYTES = 20 * 1024  # 20 KB

# Hardcoded user-home paths across Windows, macOS, and Linux.
_HOME_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[/\\]Users[/\\][^\s\"'`<>|),;]+|/Users/[^\s\"'`<>|),;]+|/home/[^\s\"'`<>|),;]+)"
)

# Markdown links and image targets: [text](target) or ![alt](target).
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

# Secret assignments in Markdown prose/code blocks (e.g. API_SECRET = "value", export TOKEN="value").
_MD_SECRET_ASSIGN_RE = re.compile(
    r"""(?:^|[\s`"'])(?:export\s+)?([A-Z0-9_]*(?:API_KEY|API_SECRET|ACCESS_TOKEN|AUTH_TOKEN|CLIENT_SECRET|PRIVATE_KEY|SECRET_KEY|PASSWORD|PASSWD|SECRET|TOKEN))[ \t]*[:=][ \t]*(?:"([^"\n]+)"|'([^'\n]+)'|([^\s`"';,#]+))""",
)
_BEARER_INLINE_RE = re.compile(r"\bBearer\s+([A-Za-z0-9._~+/=-]{12,})\b")
_SCHEMA_WORDS = frozenset(
    {"string", "integer", "number", "boolean", "object", "array", "optional", "required", "true", "false"}
)


def _make_diag(
    rule_id: str,
    message: str,
    path: str,
    line: Optional[int] = None,
    suggestion: Optional[str] = None,
) -> Diagnostic:
    rule = RULES[rule_id]
    return Diagnostic(
        rule_id=rule.rule_id,
        severity=rule.severity,
        category=rule.category,
        message=message,
        path=path,
        line=line,
        suggestion=suggestion or rule.help_text,
    )


def _strip_inline_code(line: str) -> str:
    """Remove inline backtick spans from a Markdown line so code syntax isn't treated as links."""
    return re.sub(r"`[^`]*`", "", line)


def _clean_link_target(raw_target: str) -> str:
    target = raw_target.strip()
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")].strip()
    else:
        # Strip optional markdown link title: path "title" or path 'title'.
        m = re.match(r'^(\S+)\s+["\'].*["\']$', target)
        if m:
            target = m.group(1)
    return target


def discover_skill_files(
    targets: Sequence[Path],
    excludes: Sequence[str] = (),
    config_root: Optional[Path] = None,
) -> List[Path]:
    """Discover SKILL.md files under targets while skipping excluded directories and globs."""
    root = (config_root or Path.cwd()).resolve()
    explicit_targets = [t.resolve() for t in targets]
    found: List[Path] = []
    seen = set()

    for target in targets:
        resolved = target.resolve()
        if resolved.is_file():
            if resolved.name == "SKILL.md" and not is_path_excluded(
                resolved, excludes, root, explicit_targets
            ):
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
            continue

        if resolved.is_dir():
            for candidate in iter_walk_files(resolved, SKIP_DIRS):
                if candidate.name != "SKILL.md":
                    continue
                cand_res = candidate.resolve()
                if is_path_excluded(cand_res, excludes, root, explicit_targets):
                    continue
                if cand_res not in seen:
                    seen.add(cand_res)
                    found.append(cand_res)

    return sorted(found, key=lambda p: p.as_posix())


def audit_skill_file(
    path: Path,
    base_dir: Optional[Path] = None,
) -> List[Diagnostic]:
    """Audit a single SKILL.md file against SKL001-SKL009."""
    rel_path = display_path(path, base_dir)
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        return [
            _make_diag(
                "SKL001",
                f"Unable to read SKILL.md: {exc}",
                rel_path,
                line=1,
            )
        ]

    raw_text = raw_bytes.decode("utf-8", errors="replace")
    lines = raw_text.splitlines()
    diagnostics: List[Diagnostic] = []

    # SKL009: Oversized SKILL.md advisory (>500 lines or >20KB).
    if len(lines) > _MAX_LINES or len(raw_bytes) > _MAX_BYTES:
        diagnostics.append(
            _make_diag(
                "SKL009",
                f"SKILL.md is large ({len(lines)} lines, {len(raw_bytes)} bytes); exceeds {_MAX_LINES} lines or {_MAX_BYTES} bytes.",
                rel_path,
                line=1,
            )
        )

    fm = parse_frontmatter(raw_text)
    if not fm.has_frontmatter or not fm.closed:
        msg = (
            "SKILL.md YAML frontmatter block starting at line 1 is unclosed."
            if fm.has_frontmatter and not fm.closed
            else "SKILL.md is missing required YAML frontmatter delimited by '---'."
        )
        diagnostics.append(_make_diag("SKL001", msg, rel_path, line=1))
    else:
        raw_name = fm.data.get("name")
        raw_desc = fm.data.get("description")
        name_line = fm.field_lines.get("name", fm.start_line or 1)
        desc_line = fm.field_lines.get("description", fm.start_line or 1)

        name_str = raw_name.strip() if isinstance(raw_name, str) else ""
        desc_str = raw_desc.strip() if isinstance(raw_desc, str) else ""

        if not name_str:
            diagnostics.append(
                _make_diag(
                    "SKL002",
                    "Frontmatter is missing required non-empty 'name' field.",
                    rel_path,
                    line=name_line,
                )
            )
        else:
            if len(name_str) > _MAX_SKILL_NAME_LEN or not _SKILL_SLUG_RE.match(name_str):
                diagnostics.append(
                    _make_diag(
                        "SKL003",
                        f"Skill name '{name_str}' is not a valid lowercase kebab-case slug (1-{_MAX_SKILL_NAME_LEN} chars).",
                        rel_path,
                        line=name_line,
                    )
                )
            parent_name = path.resolve().parent.name
            if parent_name and name_str != parent_name:
                diagnostics.append(
                    _make_diag(
                        "SKL004",
                        f"Skill name '{name_str}' does not match parent directory '{parent_name}'.",
                        rel_path,
                        line=name_line,
                    )
                )

        if not desc_str:
            diagnostics.append(
                _make_diag(
                    "SKL002",
                    "Frontmatter is missing required non-empty 'description' field.",
                    rel_path,
                    line=desc_line,
                )
            )
        else:
            if len(desc_str) < _MIN_DESC_LEN:
                diagnostics.append(
                    _make_diag(
                        "SKL005",
                        f"Skill description is too short ({len(desc_str)} chars; minimum {_MIN_DESC_LEN}).",
                        rel_path,
                        line=desc_line,
                    )
                )
            elif len(desc_str) > _MAX_DESC_LEN:
                diagnostics.append(
                    _make_diag(
                        "SKL005",
                        f"Skill description exceeds maximum length ({len(desc_str)} chars; maximum {_MAX_DESC_LEN}).",
                        rel_path,
                        line=desc_line,
                    )
                )

    # Line-by-line body/content checks: SKL006 (links), SKL007 (home paths), SKL008 (secrets).
    skill_dir = path.resolve().parent
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx, line in enumerate(lines, start=1):
        # Track fenced code blocks so SKL006 doesn't flag code examples, while SKL007/SKL008 scan everything.
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
                fence_char = ""
                fence_len = 0

        # SKL007: Hardcoded user-home absolute paths.
        home_match = _HOME_PATH_RE.search(line)
        if home_match:
            diagnostics.append(
                _make_diag(
                    "SKL007",
                    f"Hardcoded user-home absolute path '{home_match.group(0)}' reduces portability.",
                    rel_path,
                    line=idx,
                )
            )

        # SKL008: Hardcoded secrets in skill markdown.
        emitted_secret_on_line = False
        token_kind = match_known_token(line)
        if token_kind:
            diagnostics.append(
                _make_diag(
                    "SKL008",
                    f"Hardcoded {token_kind} detected in SKILL.md.",
                    rel_path,
                    line=idx,
                )
            )
            emitted_secret_on_line = True

        if not emitted_secret_on_line:
            bearer_match = _BEARER_INLINE_RE.search(line)
            if bearer_match:
                cand = bearer_match.group(1)
                if not is_env_reference(cand) and not is_placeholder_value(cand):
                    diagnostics.append(
                        _make_diag(
                            "SKL008",
                            "Hardcoded Bearer token detected in SKILL.md.",
                            rel_path,
                            line=idx,
                        )
                    )
                    emitted_secret_on_line = True

        if not emitted_secret_on_line:
            assign_match = _MD_SECRET_ASSIGN_RE.search(line)
            if assign_match:
                key_name = assign_match.group(1)
                raw_val = (
                    assign_match.group(2)
                    or assign_match.group(3)
                    or assign_match.group(4)
                    or ""
                ).strip()
                is_unquoted = assign_match.group(2) is None and assign_match.group(3) is None
                if (
                    raw_val
                    and not (is_unquoted and raw_val.lower() in _SCHEMA_WORDS)
                    and not is_env_reference(raw_val)
                    and not is_placeholder_value(raw_val)
                ):
                    diagnostics.append(
                        _make_diag(
                            "SKL008",
                            f"Hardcoded secret assignment for '{key_name}' detected in SKILL.md.",
                            rel_path,
                            line=idx,
                        )
                    )

        # SKL006: Broken relative markdown/file links (outside fenced code blocks and inline code).
        if not in_fence:
            prose_only = _strip_inline_code(line)
            for link_match in _MD_LINK_RE.finditer(prose_only):
                target = _clean_link_target(link_match.group(1))
                if not target or target.startswith("#"):
                    continue
                if _URI_SCHEME_RE.match(target):
                    continue
                if "<" in target or ">" in target or "{" in target or "}" in target:
                    continue
                # Strip fragment (#...) and query (?...).
                file_part = target.split("#", 1)[0].split("?", 1)[0].strip()
                if not file_part:
                    continue
                decoded = unquote(file_part).replace("\\", "/")
                if decoded.startswith("/"):
                    # Absolute repo-relative or filesystem path; check relative to skill_dir only if non-root.
                    continue
                resolved_target = (skill_dir / decoded).resolve()
                if not resolved_target.exists():
                    diagnostics.append(
                        _make_diag(
                            "SKL006",
                            f"Broken relative markdown link target '{target}' (file not found).",
                            rel_path,
                            line=idx,
                        )
                    )

    return diagnostics
