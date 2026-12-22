"""Read the block-style subset of YAML used by MCP inventories."""

from __future__ import annotations

import json
import re
from typing import Any

from .frontmatter import _split_flow_items, _strip_inline_comment

_PAIR = re.compile(r"""^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[\w.-]+):(?:\s+(.*)|$)""")
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$")


class YamlConfigError(ValueError):
    def __init__(self, line: int, column: int, message: str) -> None:
        super().__init__(message)
        self.line = line
        self.column = column


def _scalar(value: str, line: int, column: int, *, flow_item: bool = False) -> Any:
    error = YamlConfigError(line, column, "Unsupported or malformed YAML value.")
    if not value:
        raise error
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError) as exc:
            raise error from exc
        if isinstance(parsed, str):
            return parsed
        raise error
    if value.startswith("'"):
        if re.fullmatch(r"'(?:[^']|'')*'", value):
            return value[1:-1].replace("''", "'")
        raise error
    if _NUMBER.fullmatch(value):
        try:
            return json.loads(value)
        except ValueError as exc:
            raise error from exc
    if value.lower() in {"null", "true", "false", "~"}:
        return {"null": None, "~": None, "true": True, "false": False}[value.lower()]
    if not flow_item and value == "{}":
        return {}
    if not flow_item and value.startswith("[") and value.endswith("]"):
        body = value[1:-1].strip()
        if not body:
            return []
        parts = _split_flow_items(body)
        return [_scalar(part.strip(), line, column, flow_item=True) for part in parts]
    if value[0] in '!&*|>{[?%@' or ": " in value or value.endswith(":"):
        raise error
    if flow_item and any(char in value for char in "[]{}"):
        raise error
    return value


def parse_mcp_yaml(text: str) -> tuple[Any, dict[tuple[str, ...], int]]:
    """Parse one block-style document and record source lines for mapping keys."""
    lines = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        indent = len(raw) - len(raw.lstrip(" "))
        content = _strip_inline_comment(raw[indent:])
        if not content.strip():
            continue
        if content.startswith("\t"):
            raise YamlConfigError(lineno, indent + 1, "Indent with spaces.")
        lines.append((lineno, indent, content))
    if lines and lines[0][1:] == (0, "---"):
        lines.pop(0)
    if lines and lines[-1][1:] == (0, "..."):
        lines.pop()
    line_map: dict[tuple[str, ...], int] = {}
    if not lines:
        return None, line_map

    def block(index: int, keys: tuple[str, ...]) -> tuple[Any, int]:
        lineno, indent, first = lines[index]
        if len(keys) > 32:
            raise YamlConfigError(lineno, indent + 1, "MCP YAML is nested too deeply.")
        sequence = first.startswith("- ")
        result: Any = [] if sequence else {}
        while index < len(lines):
            lineno, spaces, content = lines[index]
            if spaces < indent:
                break
            if spaces != indent:
                raise YamlConfigError(lineno, spaces + 1, "Unexpected indentation.")
            if sequence:
                if not content.startswith("- "):
                    raise YamlConfigError(lineno, spaces + 1, "Expected a scalar list item.")
                line_map[(*keys, str(len(result)))] = lineno
                result.append(_scalar(content[2:].strip(), lineno, spaces + 3, flow_item=True))
                index += 1
                continue
            match = _PAIR.fullmatch(content)
            if not match:
                raise YamlConfigError(lineno, spaces + 1, "Expected a mapping key followed by a colon.")
            raw_key, raw_value = match.groups()
            key = _scalar(raw_key, lineno, spaces + 1) if raw_key.startswith(("'", '"')) else raw_key
            if key in result:
                raise YamlConfigError(lineno, spaces + 1, f"Duplicate mapping key {key!r}.")
            key_path = (*keys, key)
            line_map[key_path] = lineno
            index += 1
            if raw_value:
                result[key] = _scalar(raw_value, lineno, spaces + match.start(2) + 1)
            elif index < len(lines) and lines[index][1] > indent:
                result[key], index = block(index, key_path)
            else:
                result[key] = None
        return result, index

    if lines[0][1] != 0:
        raise YamlConfigError(lines[0][0], 1, "Start the document at column one.")
    result, _ = block(0, ())
    return result, line_map
