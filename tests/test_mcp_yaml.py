"""Test YAML discovery, parsing and diagnostics through the existing auditor."""

from pathlib import Path

import pytest

from mcp_skill_doctor.mcp_auditor import audit_mcp_file, discover_mcp_configs
from mcp_skill_doctor.mcp_yaml import parse_mcp_yaml

FIXTURES = Path(__file__).parent / "fixtures" / "mcp-yaml"


def test_yaml_config_is_discovered_and_audited(tmp_path):
    path = tmp_path / ".cursor" / "mcp.yml"
    path.parent.mkdir()
    path.write_bytes((FIXTURES / "valid.yml").read_bytes())
    assert discover_mcp_configs([tmp_path]) == [path]
    assert audit_mcp_file(path, runtime_checks=False) == []
    data, lines = parse_mcp_yaml(path.read_text())
    assert data["mcpServers"]["local server"]["args"] == ["--from", "sample#inventory", "sample-mcp"]
    assert data["mcpServers"]["remote"]["url"] == "https://example.com/mcp#inventory"
    assert lines[("mcpServers", "local server", "args", "1")] == 7


def test_malformed_yaml_reports_source_line():
    diagnostic, = audit_mcp_file(FIXTURES / "malformed.yaml", runtime_checks=False)
    assert diagnostic.rule_id == "MCP001"
    assert (diagnostic.line, diagnostic.column) == (3, 14)


def test_yaml_uses_the_existing_server_validation(tmp_path):
    config = tmp_path / "mcp.yaml"
    config.write_text("servers:\n  sample:\n    args: [one, 'two, three']\n")
    assert [d.rule_id for d in audit_mcp_file(config, runtime_checks=False)] == ["MCP003"]
    data, _ = parse_mcp_yaml(config.read_text())
    assert data["servers"]["sample"]["args"] == ["one", "two, three"]


@pytest.mark.parametrize(
    "content,line",
    [
        ("servers:\n  sample: {}\n  sample: {}\n", 3),
        ("servers:\n  sample:\n    command: *ref\n", 3),
        ("servers:\n  sample:\n    args: [one, [two]]\n", 3),
        ("servers:\n\tunexpected: {}\n", 2),
    ],
)
def test_invalid_or_unsupported_yaml_fails_with_a_diagnostic(tmp_path, content, line):
    path = tmp_path / "mcp.yaml"
    path.write_text(content)
    diagnostic, = audit_mcp_file(path, runtime_checks=False)
    assert diagnostic.rule_id == "MCP001"
    assert diagnostic.line == line
