"""Auditor and auto-discovery for MCP server JSON configuration files."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from ._utils import (
    SKIP_DIRS,
    display_path,
    is_env_reference,
    is_path_excluded,
    is_placeholder_value,
    is_sensitive_key,
    iter_walk_files,
    match_known_token,
)
from .models import Diagnostic
from .rules import RULES

MCP_CONFIG_FILENAMES = frozenset(
    {
        "mcp.json",
        ".mcp.json",
        "mcp_config.json",
        "claude_desktop_config.json",
    }
)

_SCRIPT_EXTENSIONS = (
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".sh",
    ".ps1",
    ".rb",
    ".jar",
    ".exe",
    ".bat",
    ".cmd",
)

_SHELL_COMMANDS = frozenset({"sh", "bash", "zsh", "dash", "fish", "cmd", "powershell", "pwsh"})
_SHELL_EXEC_FLAGS = frozenset({"-c", "/c", "-command", "-encodedcommand", "-enc"})
_LOCALHOST_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

_ARG_SECRET_EQ_RE = re.compile(
    r"^--?(?:api[-_]?key|api[-_]?secret|token|secret|password|passwd|auth[-_]?token|access[-_]?token)=(.+)$",
    re.IGNORECASE,
)
_ARG_SECRET_FLAG_RE = re.compile(
    r"^--?(?:api[-_]?key|api[-_]?secret|token|secret|password|passwd|auth[-_]?token|access[-_]?token)$",
    re.IGNORECASE,
)

_JSON_TOKEN_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|\{|\}|\[|\]|:|,|true|false|null|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'
)


def _index_json_lines(text: str) -> Dict[Tuple[str, ...], int]:
    """Map JSON object/array key paths to 1-based line numbers."""
    tokens = list(_JSON_TOKEN_RE.finditer(text))
    line_map: Dict[Tuple[str, ...], int] = {}
    pos = 0
    total = len(tokens)

    def line_of(tok: re.Match[str]) -> int:
        return text.count("\n", 0, tok.start()) + 1

    def parse_value(path: Tuple[str, ...]) -> None:
        nonlocal pos
        if pos >= total:
            return
        tok = tokens[pos]
        val = tok.group(0)
        if val == "{":
            pos += 1
            if pos < total and tokens[pos].group(0) == "}":
                pos += 1
                return
            while pos < total:
                key_tok = tokens[pos]
                if not key_tok.group(0).startswith('"'):
                    break
                try:
                    key_str = str(json.loads(key_tok.group(0)))
                except ValueError:
                    key_str = key_tok.group(0).strip('"')
                key_line = line_of(key_tok)
                sub_path = path + (key_str,)
                line_map.setdefault(sub_path, key_line)
                pos += 1
                if pos < total and tokens[pos].group(0) == ":":
                    pos += 1
                parse_value(sub_path)
                if pos < total and tokens[pos].group(0) == ",":
                    pos += 1
                    continue
                if pos < total and tokens[pos].group(0) == "}":
                    pos += 1
                    break
                break
        elif val == "[":
            pos += 1
            idx = 0
            if pos < total and tokens[pos].group(0) == "]":
                pos += 1
                return
            while pos < total:
                elem_tok = tokens[pos]
                sub_path = path + (str(idx),)
                line_map.setdefault(sub_path, line_of(elem_tok))
                parse_value(sub_path)
                idx += 1
                if pos < total and tokens[pos].group(0) == ",":
                    pos += 1
                    continue
                if pos < total and tokens[pos].group(0) == "]":
                    pos += 1
                    break
                break
        else:
            pos += 1

    if tokens:
        parse_value(())
    return line_map


def _make_diag(
    rule_id: str,
    message: str,
    path: str,
    line: Optional[int] = None,
    suggestion: Optional[str] = None,
    column: Optional[int] = None,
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
        column=column,
    )


def _has_template_var(value: str) -> bool:
    return "${" in value or "{{" in value


def _is_windows_drive_abs(value: str) -> bool:
    return len(value) >= 3 and value[0].isalpha() and value[1] == ":" and value[2] in ("/", "\\")


def _is_relative_path_arg(arg: str) -> bool:
    s = arg.strip()
    if not s or s.startswith("-") or s.startswith("@") or "://" in s or _has_template_var(s):
        return False
    if s.startswith(("./", "../", ".\\", "..\\")):
        return True
    if s.startswith("/") or _is_windows_drive_abs(s):
        return False
    if "/" in s or "\\" in s:
        return True
    return s.lower().endswith(_SCRIPT_EXTENSIONS)


def _is_local_script_arg(arg: str) -> bool:
    s = arg.strip()
    if not s or s.startswith("-") or s.startswith("@") or "://" in s or _has_template_var(s):
        return False
    if s.startswith(("./", "../", ".\\", "..\\")):
        return True
    return s.lower().endswith(_SCRIPT_EXTENSIONS)


def _command_exists(command: str, config_dir: Path) -> bool:
    cmd = command.strip()
    if not cmd or _has_template_var(cmd):
        return True
    if "/" in cmd or "\\" in cmd or cmd.startswith(".") or _is_windows_drive_abs(cmd):
        candidate = Path(cmd)
        if not candidate.is_absolute():
            candidate = (config_dir / candidate).resolve()
        if candidate.is_file():
            if os.name == "nt" or os.access(candidate, os.X_OK):
                return True
        return shutil.which(str(candidate)) is not None
    return shutil.which(cmd) is not None


def _script_exists(script_arg: str, config_dir: Path) -> bool:
    candidate = Path(script_arg.strip())
    if not candidate.is_absolute():
        candidate = (config_dir / candidate).resolve()
    return candidate.exists()


def discover_mcp_configs(
    targets: Sequence[Path],
    excludes: Sequence[str] = (),
    config_root: Optional[Path] = None,
) -> List[Path]:
    """Discover MCP configuration files under targets while skipping excluded paths."""
    root = (config_root or Path.cwd()).resolve()
    explicit_targets = [t.resolve() for t in targets]
    found: List[Path] = []
    seen = set()

    for target in targets:
        resolved = target.resolve()
        if resolved.is_file():
            if resolved.name == ".mcp-doctor.json":
                continue
            if not is_path_excluded(resolved, excludes, root, explicit_targets):
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
            continue

        if resolved.is_dir():
            for candidate in iter_walk_files(resolved, SKIP_DIRS):
                if candidate.name not in MCP_CONFIG_FILENAMES:
                    continue
                cand_res = candidate.resolve()
                if is_path_excluded(cand_res, excludes, root, explicit_targets):
                    continue
                if cand_res not in seen:
                    seen.add(cand_res)
                    found.append(cand_res)

    return sorted(found, key=lambda p: p.as_posix())


def audit_mcp_file(
    path: Path,
    runtime_checks: bool = True,
    base_dir: Optional[Path] = None,
) -> List[Diagnostic]:
    """Audit a single MCP configuration file and return diagnostics."""
    rel_path = display_path(path, base_dir)
    try:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [
            _make_diag(
                "MCP001",
                f"Unable to read MCP config file: {exc}",
                rel_path,
                line=1,
            )
        ]

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return [
            _make_diag(
                "MCP001",
                f"Invalid JSON syntax at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                rel_path,
                line=exc.lineno,
                column=exc.colno,
            )
        ]

    if not isinstance(data, dict):
        return [
            _make_diag(
                "MCP002",
                "MCP config root must be a JSON object containing 'mcpServers' or 'servers'.",
                rel_path,
                line=1,
            )
        ]

    line_map = _index_json_lines(raw_text)
    container_key: Optional[str] = None
    for candidate_key in ("mcpServers", "servers"):
        if candidate_key in data:
            container_key = candidate_key
            break

    if container_key is None:
        return [
            _make_diag(
                "MCP002",
                "Missing top-level 'mcpServers' or 'servers' object in MCP config.",
                rel_path,
                line=1,
            )
        ]

    servers = data[container_key]
    if not isinstance(servers, dict):
        return [
            _make_diag(
                "MCP002",
                f"'{container_key}' must be a JSON object mapping server names to configurations.",
                rel_path,
                line=line_map.get((container_key,), 1),
            )
        ]

    diagnostics: List[Diagnostic] = []
    config_dir = path.resolve().parent

    for server_name, server_cfg in servers.items():
        srv_path = (container_key, server_name)
        srv_line = line_map.get(srv_path, 1)

        if not isinstance(server_cfg, dict):
            diagnostics.append(
                _make_diag(
                    "MCP003",
                    f"Server '{server_name}' must be a JSON object with 'command' or 'url'.",
                    rel_path,
                    line=srv_line,
                )
            )
            continue

        if len(server_cfg) == 0:
            diagnostics.append(
                _make_diag(
                    "MCP007",
                    f"Server '{server_name}' has an empty configuration block ({{}}).",
                    rel_path,
                    line=srv_line,
                )
            )
            continue

        command = server_cfg.get("command")
        url = server_cfg.get("url")
        args = server_cfg.get("args")
        env = server_cfg.get("env")
        headers = server_cfg.get("headers")

        has_command = isinstance(command, str) and bool(command.strip())
        has_url = isinstance(url, str) and bool(url.strip())

        if has_command and has_url:
            diagnostics.append(
                _make_diag(
                    "MCP007",
                    f"Server '{server_name}' defines both 'command' and 'url'; specify only one transport.",
                    rel_path,
                    line=line_map.get(srv_path + ("url",), srv_line),
                )
            )
        elif not has_command and not has_url:
            diagnostics.append(
                _make_diag(
                    "MCP003",
                    f"Server '{server_name}' is missing both 'command' and 'url'.",
                    rel_path,
                    line=srv_line,
                )
            )

        # Runtime & path & shell checks for command.
        if has_command:
            assert isinstance(command, str)
            cmd_line = line_map.get(srv_path + ("command",), srv_line)
            if _is_relative_path_arg(command):
                diagnostics.append(
                    _make_diag(
                        "MCP009",
                        f"Server '{server_name}' uses non-portable relative command path '{command}'.",
                        rel_path,
                        line=cmd_line,
                    )
                )
            if runtime_checks and not _command_exists(command, config_dir):
                diagnostics.append(
                    _make_diag(
                        "MCP005",
                        f"Server '{server_name}' command '{command}' was not found on PATH or disk.",
                        rel_path,
                        line=cmd_line,
                    )
                )

            base_cmd = Path(command.strip()).name.lower()
            for suffix in (".exe", ".cmd", ".bat"):
                if base_cmd.endswith(suffix):
                    base_cmd = base_cmd[: -len(suffix)]
            arg_list = [a for a in args if isinstance(a, str)] if isinstance(args, list) else []
            if server_cfg.get("shell") is True or (
                base_cmd in _SHELL_COMMANDS
                and any(a.strip().lower() in _SHELL_EXEC_FLAGS for a in arg_list)
            ):
                diagnostics.append(
                    _make_diag(
                        "MCP010",
                        f"Server '{server_name}' uses risky shell command invocation ('{command}').",
                        rel_path,
                        line=cmd_line,
                    )
                )

        # URL security and embedded credentials checks.
        if has_url:
            assert isinstance(url, str)
            url_line = line_map.get(srv_path + ("url",), srv_line)
            parsed = urlsplit(url.strip())
            if parsed.password:
                diagnostics.append(
                    _make_diag(
                        "MCP004",
                        f"Server '{server_name}' embeds credentials inside 'url'.",
                        rel_path,
                        line=url_line,
                    )
                )
            if parsed.scheme.lower() == "http":
                host = (parsed.hostname or "").lower()
                if host not in _LOCALHOST_HOSTS:
                    diagnostics.append(
                        _make_diag(
                            "MCP010",
                            f"Server '{server_name}' uses insecure non-localhost HTTP URL '{url}'.",
                            rel_path,
                            line=url_line,
                        )
                    )

        def report_non_string(field: str, line: Optional[int]) -> None:
            diagnostics.append(
                _make_diag(
                    "MCP011",
                    f"Server '{server_name}' requires a string for {field}.",
                    rel_path,
                    line=line,
                )
            )

        # Args checks: secrets, missing scripts, relative paths.
        if isinstance(args, list):
            expect_secret_value = False
            for idx, arg_str in enumerate(args):
                arg_line = line_map.get(srv_path + ("args", str(idx)), line_map.get(srv_path + ("args",), srv_line))

                if not isinstance(arg_str, str):
                    report_non_string(f"args[{idx}]", arg_line)
                    expect_secret_value = False
                    continue
                if expect_secret_value:
                    expect_secret_value = False
                    if not is_env_reference(arg_str) and not is_placeholder_value(arg_str):
                        diagnostics.append(
                            _make_diag(
                                "MCP004",
                                f"Server '{server_name}' passes a hardcoded secret argument in 'args'.",
                                rel_path,
                                line=arg_line,
                            )
                        )
                        continue

                token_kind = match_known_token(arg_str)
                if token_kind:
                    diagnostics.append(
                        _make_diag(
                            "MCP004",
                            f"Server '{server_name}' contains a hardcoded {token_kind} in 'args'.",
                            rel_path,
                            line=arg_line,
                        )
                    )
                else:
                    eq_match = _ARG_SECRET_EQ_RE.match(arg_str)
                    if eq_match:
                        val = eq_match.group(1).strip()
                        if not is_env_reference(val) and not is_placeholder_value(val):
                            diagnostics.append(
                                _make_diag(
                                    "MCP004",
                                    f"Server '{server_name}' passes a hardcoded secret in 'args' flag.",
                                    rel_path,
                                    line=arg_line,
                                )
                            )
                    elif _ARG_SECRET_FLAG_RE.match(arg_str):
                        expect_secret_value = True

                # Check relative paths & missing script paths (split multi-token shell strings cleanly).
                if " " in arg_str and not arg_str.startswith("-") and not (config_dir / arg_str).exists():
                    tokens_to_check = arg_str.split()
                else:
                    tokens_to_check = [arg_str]

                seen_rel = False
                seen_missing = False
                for piece in tokens_to_check:
                    if not seen_rel and _is_relative_path_arg(piece):
                        diagnostics.append(
                            _make_diag(
                                "MCP009",
                                f"Server '{server_name}' uses non-portable relative path '{piece}' in 'args'.",
                                rel_path,
                                line=arg_line,
                            )
                        )
                        seen_rel = True
                    if runtime_checks and not seen_missing and _is_local_script_arg(piece):
                        if not _script_exists(piece, config_dir):
                            diagnostics.append(
                                _make_diag(
                                    "MCP006",
                                    f"Server '{server_name}' references missing local script '{piece}' in 'args'.",
                                    rel_path,
                                    line=arg_line,
                                )
                            )
                            seen_missing = True

        # Env checks: MCP004 hardcoded secrets & MCP008 placeholders.
        if isinstance(env, dict):
            for env_key, env_val in env.items():
                env_line = line_map.get(srv_path + ("env", env_key), line_map.get(srv_path + ("env",), srv_line))
                if not isinstance(env_val, str):
                    report_non_string(f"env[{env_key!r}]", env_line)
                    continue
                val_str = env_val
                if is_env_reference(val_str):
                    continue
                token_kind = match_known_token(val_str)
                if token_kind:
                    diagnostics.append(
                        _make_diag(
                            "MCP004",
                            f"Server '{server_name}' has hardcoded {token_kind} in env '{env_key}'.",
                            rel_path,
                            line=env_line,
                        )
                    )
                    continue
                if is_sensitive_key(str(env_key)):
                    if is_placeholder_value(val_str):
                        diagnostics.append(
                            _make_diag(
                                "MCP008",
                                f"Server '{server_name}' uses empty or placeholder value for sensitive env '{env_key}'.",
                                rel_path,
                                line=env_line,
                            )
                        )
                    else:
                        diagnostics.append(
                            _make_diag(
                                "MCP004",
                                f"Server '{server_name}' hardcodes sensitive env '{env_key}'.",
                                rel_path,
                                line=env_line,
                            )
                        )

        # Headers checks: MCP004 hardcoded secrets & MCP008 placeholders.
        if isinstance(headers, dict):
            for hdr_key, hdr_val in headers.items():
                hdr_line = line_map.get(
                    srv_path + ("headers", hdr_key),
                    line_map.get(srv_path + ("headers",), srv_line),
                )
                if not isinstance(hdr_val, str):
                    report_non_string(f"headers[{hdr_key!r}]", hdr_line)
                    continue
                val_str = hdr_val
                if is_env_reference(val_str):
                    continue
                token_kind = match_known_token(val_str)
                if token_kind:
                    diagnostics.append(
                        _make_diag(
                            "MCP004",
                            f"Server '{server_name}' has hardcoded {token_kind} in header '{hdr_key}'.",
                            rel_path,
                            line=hdr_line,
                        )
                    )
                    continue
                if is_sensitive_key(str(hdr_key)) or val_str.strip().lower().startswith("bearer "):
                    if is_placeholder_value(val_str):
                        diagnostics.append(
                            _make_diag(
                                "MCP008",
                                f"Server '{server_name}' uses empty or placeholder value in sensitive header '{hdr_key}'.",
                                rel_path,
                                line=hdr_line,
                            )
                        )
                    else:
                        diagnostics.append(
                            _make_diag(
                                "MCP004",
                                f"Server '{server_name}' hardcodes credential in header '{hdr_key}'.",
                                rel_path,
                                line=hdr_line,
                            )
                        )

    return diagnostics
