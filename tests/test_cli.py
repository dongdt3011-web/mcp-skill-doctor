"""Unit tests for CLI commands, flags, config auto-loading, and exit codes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcp_skill_doctor.cli import main


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_cli_version_and_rules(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    assert "0.1.0" in capsys.readouterr().out

    assert main(["rules"]) == 0
    rules_text = capsys.readouterr().out
    assert "MCP001" in rules_text and "SKL009" in rules_text

    assert main(["rules", "--format", "json"]) == 0
    rules_json = json.loads(capsys.readouterr().out)
    assert rules_json["count"] == 19


def test_cli_init_config_lifecycle(tmp_path: Path) -> None:
    cfg_path = tmp_path / ".mcp-doctor.json"
    assert main(["init-config", "--output", str(cfg_path)]) == 0
    assert cfg_path.is_file()
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert "exclude" in data and "ignore" in data

    # Refuses overwrite without --force.
    assert main(["init-config", "--output", str(cfg_path)]) == 2
    assert main(["init-config", "--output", str(cfg_path), "--force"]) == 0


def test_cli_fail_on_and_ignore_flags(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "warn-only": {
                        "url": "http://staging.example.com/sse",
                        "headers": {"Authorization": "Bearer REPLACE_ME"},
                    }
                }
            }
        ),
    )

    # Warnings only -> fail-on error passes (0), fail-on warning fails (1).
    assert main(["scan", str(tmp_path), "--no-runtime-checks", "--fail-on", "error"]) == 0
    capsys.readouterr()
    assert main(["scan", str(tmp_path), "--no-runtime-checks", "--fail-on", "warning"]) == 1
    capsys.readouterr()

    # Ignoring MCP008 and MCP010 turns warning scan back to exit 0.
    assert (
        main(
            [
                "scan",
                str(tmp_path),
                "--no-runtime-checks",
                "--fail-on",
                "warning",
                "--ignore",
                "MCP008,MCP010",
            ]
        )
        == 0
    )


def test_cli_only_filter_and_formats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(tmp_path / ".mcp.json", json.dumps({"mcpServers": {"bad": {}}}))
    _write(tmp_path / "bad-skill" / "SKILL.md", "# Missing frontmatter\n")

    assert main(["scan", str(tmp_path), "--only", "mcp", "--format", "json"]) == 1
    mcp_payload = json.loads(capsys.readouterr().out)
    assert mcp_payload["mcp_files_scanned"] == 1
    assert mcp_payload["skill_files_scanned"] == 0

    assert main(["scan", str(tmp_path), "--only", "skills", "--format", "sarif"]) == 1
    sarif_payload = json.loads(capsys.readouterr().out)
    assert sarif_payload["version"] == "2.1.0"
    assert len(sarif_payload["runs"][0]["results"]) == 1
    assert sarif_payload["runs"][0]["results"][0]["ruleId"] == "SKL001"


def test_cli_autoload_config_excludes_on_root_but_scans_explicit_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(
        tmp_path / ".mcp-doctor.json",
        json.dumps({"exclude": ["broken-sub"], "ignore": []}),
    )
    _write(
        tmp_path / "good-sub" / ".mcp.json",
        json.dumps({"mcpServers": {"ok": {"url": "https://mcp.example.com/sse"}}}),
    )
    _write(tmp_path / "broken-sub" / ".mcp.json", json.dumps({"mcpServers": {"empty": {}}}))

    monkeypatch.chdir(tmp_path)
    # Scanning root excludes broken-sub -> exits 0.
    assert main(["scan", ".", "--no-runtime-checks"]) == 0
    # Targeting broken-sub directly overrides exclusion -> exits 1.
    assert main(["scan", "broken-sub", "--no-runtime-checks"]) == 1


def test_cli_error_exit_codes(tmp_path: Path) -> None:
    assert main(["scan", str(tmp_path / "does-not-exist")]) == 2
    assert main(["scan", str(tmp_path), "--config", str(tmp_path / "missing.json")]) == 2
    bad_cfg = _write(tmp_path / "bad.json", "{not valid json")
    assert main(["scan", str(tmp_path), "--config", str(bad_cfg)]) == 2
    assert main([]) == 2


def test_examples_workspaces_cli() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    valid_dir = repo_root / "examples" / "valid-workspace"
    broken_dir = repo_root / "examples" / "broken-workspace"
    assert main(["scan", str(valid_dir), "--no-runtime-checks"]) == 0
    assert main(["scan", str(broken_dir), "--no-runtime-checks"]) == 1
