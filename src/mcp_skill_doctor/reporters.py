"""Output formatters (text, JSON, and SARIF 2.1.0) for mcp-skill-doctor."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Sequence, Union

from .models import Diagnostic, RuleDefinition, ScanReport, Severity
from .rules import list_rules

TOOL_NAME = "mcp-skill-doctor"
TOOL_VERSION = "0.1.0"
TOOL_INFO_URI = "https://github.com/dongdt3011-web/mcp-skill-doctor"
SARIF_SCHEMA_URI = "https://json.schemastore.org/sarif-2.1.0.json"


def _format_location(diag: Diagnostic) -> str:
    if diag.line is None:
        return diag.path
    if diag.column is not None:
        return f"{diag.path}:{diag.line}:{diag.column}"
    return f"{diag.path}:{diag.line}"


def render_text(
    report: ScanReport,
    fail_on: Union[Severity, str] = Severity.ERROR,
) -> str:
    """Render scan report as human-readable terminal text."""
    threshold = fail_on if isinstance(fail_on, Severity) else Severity.from_str(fail_on)
    sorted_diags = report.sorted_diagnostics()
    lines: List[str] = [
        f"{TOOL_NAME} v{TOOL_VERSION}",
        (
            f"Scanned {len(report.scanned_files)} file(s) "
            f"({report.mcp_files_scanned} MCP config(s), {report.skill_files_scanned} SKILL.md)"
        ),
        "",
    ]

    if not sorted_diags:
        lines.append("No issues found.")
    else:
        for diag in sorted_diags:
            tag = diag.severity.value.upper()
            loc = _format_location(diag)
            lines.append(f"[{tag}] {diag.rule_id} {loc}")
            lines.append(f"  {diag.message}")
            if diag.suggestion:
                lines.append(f"  -> {diag.suggestion}")
            lines.append("")

    failed = report.has_failures(threshold)
    status = f"FAILED (fail-on: {threshold.value})" if failed else "PASSED"
    if lines and lines[-1] != "":
        lines.append("")
    lines.append(
        f"Summary: {report.error_count} error(s), {report.warning_count} warning(s), "
        f"{report.info_count} info(s) across {len(report.scanned_files)} file(s) - {status}"
    )
    return "\n".join(lines)


def render_json(
    report: ScanReport,
    fail_on: Union[Severity, str] = Severity.ERROR,
) -> str:
    """Render scan report as formatted JSON."""
    payload: Dict[str, Any] = {
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
    }
    payload.update(report.to_dict(fail_on=fail_on))
    return json.dumps(payload, indent=2)


def render_sarif(report: ScanReport) -> str:
    """Render scan report as a valid SARIF 2.1.0 document."""
    all_rules = sorted(list_rules(), key=lambda r: r.rule_id)
    rule_index_map = {rule.rule_id: idx for idx, rule in enumerate(all_rules)}

    driver_rules: List[Dict[str, Any]] = []
    for rule in all_rules:
        driver_rules.append(
            {
                "id": rule.rule_id,
                "name": rule.title,
                "shortDescription": {"text": rule.title},
                "fullDescription": {"text": rule.description},
                "help": {"text": rule.help_text},
                "defaultConfiguration": {"level": rule.severity.sarif_level},
                "properties": {"category": rule.category},
            }
        )

    results: List[Dict[str, Any]] = []
    for diag in report.sorted_diagnostics():
        uri = diag.path.replace("\\", "/")
        while uri.startswith("./"):
            uri = uri[2:]
        region: Dict[str, Any] = {
            "startLine": max(1, diag.line if diag.line is not None else 1),
        }
        if diag.column is not None and diag.column >= 1:
            region["startColumn"] = diag.column

        msg_text = diag.message
        if diag.suggestion:
            msg_text = f"{diag.message} Suggestion: {diag.suggestion}"

        result_entry: Dict[str, Any] = {
            "ruleId": diag.rule_id,
            "level": diag.severity.sarif_level,
            "message": {"text": msg_text},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {
                            "uri": uri,
                            "uriBaseId": "%SRCROOT%",
                        },
                        "region": region,
                    }
                }
            ],
        }
        if diag.rule_id in rule_index_map:
            result_entry["ruleIndex"] = rule_index_map[diag.rule_id]
        results.append(result_entry)

    sarif_doc: Dict[str, Any] = {
        "$schema": SARIF_SCHEMA_URI,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "version": TOOL_VERSION,
                        "informationUri": TOOL_INFO_URI,
                        "rules": driver_rules,
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif_doc, indent=2)


def format_report(
    report: ScanReport,
    output_format: str = "text",
    fail_on: Union[Severity, str] = Severity.ERROR,
) -> str:
    """Format a ScanReport into 'text', 'json', or 'sarif'."""
    fmt = output_format.strip().lower()
    if fmt == "text":
        return render_text(report, fail_on=fail_on)
    if fmt == "json":
        return render_json(report, fail_on=fail_on)
    if fmt == "sarif":
        return render_sarif(report)
    raise ValueError(f"Unsupported output format: {output_format!r}")


def render_rules_text(rules: Sequence[RuleDefinition]) -> str:
    """Render rule catalog in human-readable table-like text."""
    lines: List[str] = [f"{TOOL_NAME} v{TOOL_VERSION} - {len(rules)} diagnostic rules", ""]
    for rule in rules:
        lines.append(
            f"{rule.rule_id} [{rule.severity.value:<7}] ({rule.category:<5}) {rule.title}"
        )
        lines.append(f"  {rule.description}")
    return "\n".join(lines)


def render_rules_json(rules: Sequence[RuleDefinition]) -> str:
    """Render rule catalog as JSON."""
    payload = {
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "count": len(rules),
        "rules": [rule.to_dict() for rule in rules],
    }
    return json.dumps(payload, indent=2)
