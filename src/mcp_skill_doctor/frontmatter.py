"""Pure-stdlib YAML frontmatter parser for SKILL.md files."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class FrontmatterResult:
    """Parsed YAML frontmatter and body metadata from a Markdown document."""

    has_frontmatter: bool
    closed: bool
    data: Dict[str, Any] = field(default_factory=dict)
    field_lines: Dict[str, int] = field(default_factory=dict)
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    body: str = ""
    body_start_line: int = 1
    errors: List[Tuple[int, str]] = field(default_factory=list)


_KEY_VALUE_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*:(.*)$")
_BLOCK_INDICATOR_RE = re.compile(r"^([|>])([+-]?)(?:\s+#.*)?$")


def _strip_inline_comment(value: str) -> str:
    """Strip an unquoted `# comment` suffix from a scalar value."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(value):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or value[idx - 1].isspace():
                return value[:idx].rstrip()
    return value.rstrip()


def _unquote_scalar(raw: str) -> Any:
    """Parse a single-line YAML scalar (quoted string, flow list, or plain string)."""
    cleaned = _strip_inline_comment(raw.strip())
    if not cleaned:
        return ""
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        inner = cleaned[1:-1]
        inner = (
            inner.replace(r"\\", "\x00")
            .replace(r'\"', '"')
            .replace(r"\n", "\n")
            .replace(r"\t", "\t")
            .replace("\x00", "\\")
        )
        return inner
    if len(cleaned) >= 2 and cleaned[0] == "'" and cleaned[-1] == "'":
        return cleaned[1:-1].replace("''", "'")
    if cleaned.startswith("[") and cleaned.endswith("]"):
        inside = cleaned[1:-1].strip()
        if not inside:
            return []
        return [_unquote_scalar(part) for part in _split_flow_items(inside)]
    return cleaned


def _split_flow_items(text: str) -> List[str]:
    """Split comma-separated items inside `[a, b]` respecting quotes."""
    items: List[str] = []
    current: List[str] = []
    in_single = False
    in_double = False
    escaped = False
    for ch in text:
        if escaped:
            current.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_double:
            current.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            current.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            current.append(ch)
        elif ch == "," and not in_single and not in_double:
            items.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    tail = "".join(current).strip()
    if tail:
        items.append(tail)
    return items


def _leading_spaces(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _fold_block_lines(lines: List[str], style: str, chomp: str) -> str:
    """Apply YAML literal (`|`) or folded (`>`) block rules."""
    if not lines:
        return ""

    # Compute common indentation from the first non-empty line.
    block_indent: Optional[int] = None
    for line in lines:
        if line.strip():
            block_indent = _leading_spaces(line)
            break

    if block_indent is None:
        raw_lines = ["" for _ in lines]
    else:
        raw_lines = [
            line[block_indent:] if len(line) >= block_indent else line.lstrip(" ")
            for line in lines
        ]

    if style == "|":
        joined = "\n".join(raw_lines)
    else:
        # Folded block: join consecutive normal lines with spaces, preserve blank lines & extra-indented lines.
        parts: List[str] = []
        prev_was_normal = False
        for line in raw_lines:
            if line == "":
                parts.append("\n")
                prev_was_normal = False
            elif line[0].isspace():
                if parts and not parts[-1].endswith("\n"):
                    parts.append("\n")
                parts.append(line + "\n")
                prev_was_normal = False
            else:
                if prev_was_normal:
                    parts.append(" " + line)
                else:
                    parts.append(line)
                prev_was_normal = True
        joined = "".join(parts)

    if chomp == "-":
        return joined.rstrip("\n")
    if chomp == "+":
        return joined + ("\n" if lines and not joined.endswith("\n") else "")
    # Default clip: single trailing newline if non-empty.
    stripped = joined.rstrip("\n")
    return f"{stripped}\n" if stripped else ""


def parse_frontmatter(text: str) -> FrontmatterResult:
    """Parse YAML frontmatter at the top of a Markdown file with exact 1-based line numbers."""
    normalized = text
    if normalized.startswith("\ufeff"):
        normalized = normalized[1:]

    lines = normalized.splitlines()
    if not lines or lines[0].strip() != "---":
        return FrontmatterResult(
            has_frontmatter=False,
            closed=False,
            body=normalized,
            body_start_line=1,
        )

    close_idx: Optional[int] = None
    for idx in range(1, len(lines)):
        stripped = lines[idx].strip()
        if stripped in ("---", "..."):
            close_idx = idx
            break

    if close_idx is None:
        return FrontmatterResult(
            has_frontmatter=True,
            closed=False,
            start_line=1,
            body=normalized,
            body_start_line=1,
            errors=[(1, "Unclosed YAML frontmatter block starting at line 1.")],
        )

    fm_lines = lines[1:close_idx]
    body_lines = lines[close_idx + 1 :]
    body = "\n".join(body_lines)
    body_start_line = close_idx + 2

    data: Dict[str, Any] = {}
    field_lines: Dict[str, int] = {}
    errors: List[Tuple[int, str]] = []

    idx = 0
    total = len(fm_lines)
    while idx < total:
        raw_line = fm_lines[idx]
        line_no = idx + 2  # 1-based line number in document
        stripped = raw_line.strip()

        if not stripped or stripped.startswith("#"):
            idx += 1
            continue

        if _leading_spaces(raw_line) > 0:
            errors.append((line_no, f"Unexpected indented line outside block: {stripped}"))
            idx += 1
            continue

        match = _KEY_VALUE_RE.match(raw_line)
        if not match:
            errors.append((line_no, f"Malformed frontmatter line: {stripped}"))
            idx += 1
            continue

        key = match.group(1)
        rest = match.group(2).strip()
        field_lines[key] = line_no

        block_match = _BLOCK_INDICATOR_RE.match(rest)
        if block_match:
            style = block_match.group(1)
            chomp = block_match.group(2)
            idx += 1
            block_lines: List[str] = []
            block_indent: Optional[int] = None
            while idx < total:
                cand = fm_lines[idx]
                if not cand.strip():
                    block_lines.append("")
                    idx += 1
                    continue
                indent = _leading_spaces(cand)
                if block_indent is None:
                    if indent == 0:
                        break
                    block_indent = indent
                if indent < block_indent:
                    break
                block_lines.append(cand)
                idx += 1
            data[key] = _fold_block_lines(block_lines, style, chomp)
            continue

        if rest == "" or rest.startswith("#"):
            # Nested mapping or list block.
            idx += 1
            nested_lines: List[str] = []
            while idx < total:
                cand = fm_lines[idx]
                if not cand.strip():
                    nested_lines.append(cand)
                    idx += 1
                    continue
                if _leading_spaces(cand) == 0:
                    break
                nested_lines.append(cand)
                idx += 1

            non_empty = [ln for ln in nested_lines if ln.strip() and not ln.strip().startswith("#")]
            if non_empty and non_empty[0].lstrip().startswith("- "):
                items: List[Any] = []
                for ln in non_empty:
                    s = ln.lstrip()
                    if s.startswith("- "):
                        items.append(_unquote_scalar(s[2:]))
                data[key] = items
            elif non_empty:
                nested_dict: Dict[str, Any] = {}
                for ln in non_empty:
                    m = _KEY_VALUE_RE.match(ln.lstrip())
                    if m:
                        nested_dict[m.group(1)] = _unquote_scalar(m.group(2))
                data[key] = nested_dict
            else:
                data[key] = ""
            continue

        data[key] = _unquote_scalar(rest)
        idx += 1

    return FrontmatterResult(
        has_frontmatter=True,
        closed=True,
        data=data,
        field_lines=field_lines,
        start_line=1,
        end_line=close_idx + 1,
        body=body,
        body_start_line=body_start_line,
        errors=errors,
    )
