"""Command-line interface and high-level scan orchestration for mcp-skill-doctor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from ._utils import display_path
from .mcp_auditor import audit_mcp_file, discover_mcp_configs
from .models import Diagnostic, ScanReport, Severity
from .reporters import format_report, render_rules_json, render_rules_text
from .rules import list_rules
from .skill_auditor import audit_skill_file, discover_skill_files

__version__ = "0.1.1"

DEFAULT_CONFIG_FILENAME = ".mcp-doctor.json"
DEFAULT_CONFIG_CONTENT = {
    "exclude": [],
    "ignore": [],
}


class ConfigError(Exception):
    """Raised when .mcp-doctor.json is missing (when explicitly specified) or invalid."""


def _load_config_file(config_path: Path) -> Dict[str, Any]:
    try:
        raw = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Unable to read config file '{config_path}': {exc}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"Invalid JSON in config file '{config_path}' at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc

    if not isinstance(data, dict):
        raise ConfigError(f"Config file '{config_path}' must contain a top-level JSON object.")

    excludes = data.get("exclude", [])
    if not isinstance(excludes, list) or not all(isinstance(item, str) for item in excludes):
        raise ConfigError(f"Config field 'exclude' in '{config_path}' must be a list of strings.")

    ignores = data.get("ignore", [])
    if not isinstance(ignores, list) or not all(isinstance(item, str) for item in ignores):
        raise ConfigError(f"Config field 'ignore' in '{config_path}' must be a list of strings.")

    if "fail_on" in data:
        if not isinstance(data["fail_on"], str) or data["fail_on"].strip().lower() not in ("error", "warning"):
            raise ConfigError(f"Config field 'fail_on' in '{config_path}' must be 'error' or 'warning'.")

    if "runtime_checks" in data and not isinstance(data["runtime_checks"], bool):
        raise ConfigError(f"Config field 'runtime_checks' in '{config_path}' must be a boolean.")

    return data


def _resolve_config(
    explicit_config: Optional[str],
    targets: Sequence[Path],
) -> Tuple[Dict[str, Any], Path]:
    """Load explicit --config or auto-discover .mcp-doctor.json from target root or cwd."""
    if explicit_config is not None:
        cfg_path = Path(explicit_config)
        if not cfg_path.is_file():
            raise ConfigError(f"Config file not found: {explicit_config}")
        return _load_config_file(cfg_path), cfg_path.resolve().parent

    # Auto-discover from target directories (or parent of target files), walking up to cwd if inside cwd.
    cwd_resolved = Path.cwd().resolve()
    candidates: List[Path] = []
    for target in targets:
        t_res = target.resolve()
        search_dir = t_res if t_res.is_dir() else t_res.parent
        cand = search_dir / DEFAULT_CONFIG_FILENAME
        if cand not in candidates:
            candidates.append(cand)
        try:
            search_dir.relative_to(cwd_resolved)
            inside_cwd = True
        except ValueError:
            inside_cwd = False
        if inside_cwd:
            cur = search_dir
            while cur != cwd_resolved and cur.parent != cur:
                cur = cur.parent
                parent_cand = cur / DEFAULT_CONFIG_FILENAME
                if parent_cand not in candidates:
                    candidates.append(parent_cand)
            cwd_cand = cwd_resolved / DEFAULT_CONFIG_FILENAME
            if cwd_cand not in candidates:
                candidates.append(cwd_cand)

    for cand in candidates:
        if cand.is_file():
            return _load_config_file(cand), cand.resolve().parent

    return {}, cwd_resolved


def _parse_ignore_list(ignore_args: Sequence[str], config_ignores: Sequence[str]) -> List[str]:
    seen: Set[str] = set()
    ordered: List[str] = []
    for entry in list(config_ignores) + list(ignore_args):
        for piece in entry.split(","):
            rule_id = piece.strip().upper()
            if rule_id and rule_id not in seen:
                seen.add(rule_id)
                ordered.append(rule_id)
    return ordered


def scan_paths(
    paths: Optional[Sequence[Path]] = None,
    *,
    runtime_checks: bool = True,
    ignore_rules: Sequence[str] = (),
    only: Optional[str] = None,
    excludes: Sequence[str] = (),
    config_root: Optional[Path] = None,
    base_dir: Optional[Path] = None,
) -> ScanReport:
    """Programmatic entry point to discover and audit MCP configs and SKILL.md files."""
    target_paths = list(paths) if paths else [Path(".")]
    root = (config_root or Path.cwd()).resolve()
    display_base = (base_dir or Path.cwd()).resolve()
    ignored_set = {r.strip().upper() for r in ignore_rules if r.strip()}

    scan_mcp = only in (None, "mcp")
    scan_skills = only in (None, "skills")

    mcp_files = (
        discover_mcp_configs(target_paths, excludes=excludes, config_root=root)
        if scan_mcp
        else []
    )
    skill_files = (
        discover_skill_files(target_paths, excludes=excludes, config_root=root)
        if scan_skills
        else []
    )

    diagnostics: List[Diagnostic] = []
    scanned_display: List[str] = []

    for mcp_file in mcp_files:
        scanned_display.append(display_path(mcp_file, display_base))
        for diag in audit_mcp_file(mcp_file, runtime_checks=runtime_checks, base_dir=display_base):
            if diag.rule_id not in ignored_set:
                diagnostics.append(diag)

    for skill_file in skill_files:
        scanned_display.append(display_path(skill_file, display_base))
        for diag in audit_skill_file(skill_file, base_dir=display_base):
            if diag.rule_id not in ignored_set:
                diagnostics.append(diag)

    return ScanReport(
        diagnostics=diagnostics,
        scanned_files=scanned_display,
        mcp_files_scanned=len(mcp_files),
        skill_files_scanned=len(skill_files),
        target_paths=[display_path(p, display_base) for p in target_paths],
        ignored_rules=sorted(ignored_set),
        runtime_checks_enabled=runtime_checks,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp-skill-doctor",
        description="Diagnose, lint, and audit MCP server configurations and Agent Skills (SKILL.md).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"mcp-skill-doctor {__version__}",
    )

    subparsers = parser.add_subparsers(dest="subcommand")

    # scan subcommand
    scan_parser = subparsers.add_parser(
        "scan",
        help="Scan paths for MCP configs and SKILL.md files.",
    )
    scan_parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="File(s) or directory path(s) to scan (default: .).",
    )
    scan_parser.add_argument(
        "--format",
        choices=("text", "json", "sarif"),
        default="text",
        help="Output format (default: text).",
    )
    scan_parser.add_argument(
        "--fail-on",
        choices=("error", "warning"),
        default=None,
        help="Minimum diagnostic severity that causes exit code 1 (default: error).",
    )
    scan_parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="RULE1,RULE2",
        help="Comma-separated rule IDs to ignore (can be passed multiple times).",
    )
    scan_parser.add_argument(
        "--config",
        default=None,
        metavar="FILE",
        help="Path to .mcp-doctor.json config file.",
    )
    scan_parser.add_argument(
        "--no-runtime-checks",
        action="store_true",
        default=False,
        help="Skip runtime PATH/disk checks (MCP005, MCP006).",
    )
    scan_parser.add_argument(
        "--only",
        choices=("mcp", "skills"),
        default=None,
        help="Restrict scan to only MCP configs or only SKILL.md files.",
    )

    # rules subcommand
    rules_parser = subparsers.add_parser(
        "rules",
        help="List all built-in diagnostic rules.",
    )
    rules_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )

    # init-config subcommand
    init_parser = subparsers.add_parser(
        "init-config",
        help="Write a starter .mcp-doctor.json configuration file.",
    )
    init_parser.add_argument(
        "--output",
        default=DEFAULT_CONFIG_FILENAME,
        help=f"Output file path (default: {DEFAULT_CONFIG_FILENAME}).",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Overwrite output file if it already exists.",
    )

    return parser


def _handle_scan(args: argparse.Namespace) -> int:
    target_paths = [Path(p) for p in args.paths]
    for target in target_paths:
        if not target.exists():
            print(f"Error: target path does not exist: {target}", file=sys.stderr)
            return 2

    try:
        config_data, config_root = _resolve_config(args.config, target_paths)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    excludes: List[str] = list(config_data.get("exclude", []))
    ignored_rules = _parse_ignore_list(args.ignore, config_data.get("ignore", []))
    fail_on_str = args.fail_on or config_data.get("fail_on") or "error"
    fail_on = Severity.from_str(fail_on_str)

    if args.no_runtime_checks:
        runtime_checks = False
    elif "runtime_checks" in config_data:
        runtime_checks = bool(config_data["runtime_checks"])
    else:
        runtime_checks = True

    base_dir = Path.cwd().resolve()
    report = scan_paths(
        target_paths,
        runtime_checks=runtime_checks,
        ignore_rules=ignored_rules,
        only=args.only,
        excludes=excludes,
        config_root=config_root,
        base_dir=base_dir,
    )

    output = format_report(report, output_format=args.format, fail_on=fail_on)
    print(output)
    return 1 if report.has_failures(fail_on) else 0


def _handle_rules(args: argparse.Namespace) -> int:
    rules = list_rules()
    if args.format == "json":
        print(render_rules_json(rules))
    else:
        print(render_rules_text(rules))
    return 0


def _handle_init_config(args: argparse.Namespace) -> int:
    out_path = Path(args.output)
    if out_path.exists() and not args.force:
        print(
            f"Error: config file already exists at '{out_path}'. Pass --force to overwrite.",
            file=sys.stderr,
        )
        return 2

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(DEFAULT_CONFIG_CONTENT, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"Error: unable to write config file '{out_path}': {exc}", file=sys.stderr)
        return 2

    print(f"Created config file: {out_path.as_posix()}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point returning process exit code (0=pass, 1=findings, 2=error)."""
    parser = _build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        # Preserve argparse's standard exit code (0 for --help/--version, 2 for CLI parse errors).
        return int(exc.code) if isinstance(exc.code, int) else 2

    if args.subcommand == "scan":
        return _handle_scan(args)
    if args.subcommand == "rules":
        return _handle_rules(args)
    if args.subcommand == "init-config":
        return _handle_init_config(args)

    parser.print_help()
    return 2
