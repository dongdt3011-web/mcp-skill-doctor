"""Unit tests for text, JSON, and SARIF 2.1.0 reporters."""

from __future__ import annotations

import json

from mcp_skill_doctor.models import Diagnostic, ScanReport, Severity
from mcp_skill_doctor.reporters import (
    render_json,
    render_rules_json,
    render_rules_text,
    render_sarif,
    render_text,
)
from mcp_skill_doctor.rules import list_rules


def _sample_report() -> ScanReport:
    return ScanReport(
        diagnostics=[
            Diagnostic(
                rule_id="MCP004",
                severity=Severity.ERROR,
                category="mcp",
                message="Hardcoded secret in env 'API_SECRET'.",
                path=".mcp.json",
                line=7,
                suggestion="Use '${API_SECRET}' instead.",
                column=5,
            ),
            Diagnostic(
                rule_id="SKL005",
                severity=Severity.WARNING,
                category="skill",
                message="Skill description is too short.",
                path="skills/demo/SKILL.md",
                line=3,
                suggestion="Write at least 20 characters.",
            ),
        ],
        scanned_files=[".mcp.json", "skills/demo/SKILL.md"],
        mcp_files_scanned=1,
        skill_files_scanned=1,
    )


def test_render_text_with_findings_and_clean_report() -> None:
    text = render_text(_sample_report(), fail_on="error")
    assert "[ERROR] MCP004 .mcp.json:7:5" in text
    assert "[WARNING] SKL005 skills/demo/SKILL.md:3" in text
    assert "FAILED (fail-on: error)" in text

    clean = render_text(
        ScanReport(scanned_files=[".mcp.json"], mcp_files_scanned=1),
        fail_on="error",
    )
    assert "No issues found." in clean
    assert "PASSED" in clean


def test_render_json_payload_structure() -> None:
    parsed = json.loads(render_json(_sample_report(), fail_on="error"))
    assert parsed["tool"] == "mcp-skill-doctor"
    assert parsed["version"] == "0.1.1"
    assert parsed["summary"]["errors"] == 1
    assert parsed["summary"]["warnings"] == 1
    assert parsed["summary"]["total"] == 2
    assert parsed["summary"]["passed"] is False
    assert len(parsed["diagnostics"]) == 2


def test_render_sarif_2_1_0_schema_compliance() -> None:
    sarif = json.loads(render_sarif(_sample_report()))
    assert sarif["version"] == "2.1.0"
    assert "2.1.0" in sarif["$schema"]
    assert len(sarif["runs"]) == 1

    run = sarif["runs"][0]
    driver = run["tool"]["driver"]
    assert driver["name"] == "mcp-skill-doctor"
    assert driver["version"] == "0.1.1"
    assert len(driver["rules"]) == 20

    results = run["results"]
    assert len(results) == 2
    first = results[0]
    assert first["ruleId"] == "MCP004"
    assert first["level"] == "error"
    assert isinstance(first["ruleIndex"], int)
    loc = first["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"]["uri"] == ".mcp.json"
    assert loc["region"]["startLine"] == 7
    assert loc["region"]["startColumn"] == 5


def test_rules_reporters_contain_all_20_rules() -> None:
    rules = list_rules()
    assert len(rules) == 20
    text = render_rules_text(rules)
    parsed = json.loads(render_rules_json(rules))
    assert parsed["count"] == 20
    ids = {r["rule_id"] for r in parsed["rules"]}
    expected = {f"MCP{i:03d}" for i in range(1, 12)} | {f"SKL{i:03d}" for i in range(1, 10)}
    assert ids == expected
    for rid in expected:
        assert rid in text
