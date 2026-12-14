"""Keep the hook entry compatible with the CLI without adding a YAML dependency."""

import shlex
from pathlib import Path

from mcp_skill_doctor.cli import main


def test_pre_commit_entry_runs_supported_offline_scan(monkeypatch, capsys):
    root = Path(__file__).resolve().parents[1]
    manifest = (root / ".pre-commit-hooks.yaml").read_text(encoding="utf-8")
    entry = next(
        line.split(":", 1)[1]
        for line in manifest.splitlines()
        if line.lstrip().startswith("entry:")
    )
    assert "pass_filenames: false" in manifest
    executable, *args = shlex.split(entry)
    assert executable == "mcp-skill-doctor"
    assert args == ["scan", "--no-runtime-checks"]

    monkeypatch.chdir(root / "examples" / "valid-workspace")
    assert main(args) == 0
    assert "1 MCP config(s), 1 SKILL.md" in capsys.readouterr().out
