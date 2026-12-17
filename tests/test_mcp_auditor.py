"""Unit tests for MCP configuration discovery and MCP001-MCP011 rules."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mcp_skill_doctor.mcp_auditor import audit_mcp_file, discover_mcp_configs


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_mcp001_invalid_json_reports_line_and_col(tmp_path: Path) -> None:
    cfg = _write(tmp_path / ".mcp.json", '{\n  "mcpServers": {\n    "bad": }\n}\n')
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in diags] == ["MCP001"]
    assert diags[0].line == 3
    assert diags[0].column is not None and diags[0].column >= 1


def test_mcp002_missing_and_invalid_container(tmp_path: Path) -> None:
    missing = _write(tmp_path / "mcp.json", json.dumps({"other": {}}))
    bad_type = _write(tmp_path / "mcp_config.json", json.dumps({"mcpServers": []}))
    non_obj_root = _write(tmp_path / ".mcp.json", json.dumps(["not", "an", "object"]))

    assert [d.rule_id for d in audit_mcp_file(missing, False, tmp_path)] == ["MCP002"]
    assert [d.rule_id for d in audit_mcp_file(bad_type, False, tmp_path)] == ["MCP002"]
    assert [d.rule_id for d in audit_mcp_file(non_obj_root, False, tmp_path)] == ["MCP002"]


def test_mcp002_accepts_vscode_servers_container(tmp_path: Path) -> None:
    cfg = _write(
        tmp_path / ".vscode" / "mcp.json",
        json.dumps({"servers": {"docs": {"url": "https://mcp.example.com/sse"}}}),
    )
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert diags == []


def test_mcp003_missing_command_and_url(tmp_path: Path) -> None:
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps({"mcpServers": {"broken": {"args": ["--port", "8000"]}}}),
    )
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in diags] == ["MCP003"]


def test_mcp004_detects_hardcoded_secrets_and_allows_env_refs(tmp_path: Path) -> None:
    synthetic_gh = "ghp_" + "a" * 36
    synthetic_sk = "sk-" + "proj-" + "b" * 24
    synthetic_aws = "AK" + "IA" + "0" * 16
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "s1": {
                        "command": "python",
                        "args": ["-m", "mod", "--api-key=" + synthetic_sk],
                        "env": {
                            "GITHUB_TOKEN": synthetic_gh,
                            "AWS_KEY": synthetic_aws,
                            "SAFE_TOKEN": "${SAFE_TOKEN}",
                        },
                    },
                    "s2": {
                        "url": "https://user:pass123@mcp.example.com/sse",
                        "headers": {
                            "Authorization": "Bearer hard-coded-token-value-123456",
                            "X-Safe-Key": "${DOCS_KEY}",
                        },
                    },
                }
            }
        ),
    )
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    rules = [d.rule_id for d in diags]
    assert rules.count("MCP004") == 5


def test_mcp005_runtime_command_missing_and_disabled_flag(tmp_path: Path) -> None:
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "missing-bin": {"command": "definitely-nonexistent-mcp-bin-xyz"},
                    "existing-bin": {"command": sys.executable},
                }
            }
        ),
    )
    with_runtime = audit_mcp_file(cfg, runtime_checks=True, base_dir=tmp_path)
    without_runtime = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in with_runtime] == ["MCP005"]
    assert without_runtime == []


def test_mcp006_missing_local_script_in_args(tmp_path: Path) -> None:
    existing_script = _write(tmp_path / "run_ok.py", "print('ok')\n")
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "bad-script": {
                        "command": sys.executable,
                        "args": [str(tmp_path / "missing_server.py")],
                    },
                    "good-script": {
                        "command": sys.executable,
                        "args": [str(existing_script)],
                    },
                }
            }
        ),
    )
    with_runtime = audit_mcp_file(cfg, runtime_checks=True, base_dir=tmp_path)
    without_runtime = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in with_runtime] == ["MCP006"]
    assert without_runtime == []


def test_mcp007_conflicting_transport_and_empty_block(tmp_path: Path) -> None:
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "empty": {},
                    "both": {"command": "python", "url": "https://mcp.example.com/sse"},
                }
            }
        ),
    )
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in diags] == ["MCP007", "MCP007"]


def test_mcp008_placeholder_and_empty_sensitive_env(tmp_path: Path) -> None:
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "svc": {
                        "command": "python",
                        "env": {
                            "OPENAI_API_KEY": "REPLACE_ME",
                            "SERVICE_TOKEN": "<TOKEN>",
                            "CLIENT_SECRET": "",
                            "AUTH_MODE": "oauth2",
                        },
                    }
                }
            }
        ),
    )
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in diags] == ["MCP008", "MCP008", "MCP008"]


def test_mcp009_relative_paths_and_scoped_npm_safe(tmp_path: Path) -> None:
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "rel": {"command": "./bin/server.py", "args": ["scripts/helper.js"]},
                    "npm": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-memory"]},
                }
            }
        ),
    )
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in diags] == ["MCP009", "MCP009"]


def test_mcp010_insecure_http_and_risky_shell(tmp_path: Path) -> None:
    cfg = _write(
        tmp_path / ".mcp.json",
        json.dumps(
            {
                "mcpServers": {
                    "insecure-remote": {"url": "http://remote.example.com/sse"},
                    "safe-localhost": {"url": "http://localhost:8080/mcp"},
                    "safe-loopback": {"url": "http://127.0.0.1:8080/mcp"},
                    "risky-shell": {"command": "bash", "args": ["-c", "python -m server"]},
                }
            }
        ),
    )
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [d.rule_id for d in diags] == ["MCP010", "MCP010"]


def test_discover_mcp_configs_skips_ignored_dirs_but_finds_editor_dirs(tmp_path: Path) -> None:
    _write(tmp_path / ".mcp.json", "{}")
    _write(tmp_path / ".cursor" / "mcp.json", "{}")
    _write(tmp_path / ".vscode" / "mcp.json", "{}")
    _write(tmp_path / "sub" / "claude_desktop_config.json", "{}")
    _write(tmp_path / "node_modules" / "pkg" / "mcp.json", "{}")
    _write(tmp_path / ".venv" / "mcp.json", "{}")
    _write(tmp_path / ".git" / "mcp.json", "{}")
    _write(tmp_path / "__pycache__" / "mcp.json", "{}")

    found = discover_mcp_configs([tmp_path], config_root=tmp_path)
    rel = [p.relative_to(tmp_path).as_posix() for p in found]
    assert rel == [
        ".cursor/mcp.json",
        ".mcp.json",
        ".vscode/mcp.json",
        "sub/claude_desktop_config.json",
    ]


def test_mcp011_non_string_entries_report_lines_without_values(tmp_path: Path) -> None:
    cfg = _write(tmp_path / ".mcp.json", """{
  "mcpServers": {
    "local": {
      "command": "python",
      "args": ["--token",
        123,
        "ok",
        null],
      "env": {
        "MODE": true,
        "OTHER": ["private-value"],
        "PORT": "123"
      }
    },
    "remote": {
      "url": "https://example.org/mcp",
      "headers": {
        "X-Count": {"nested": "private-value"},
        "X-Flag": "true"
      }
    }
  }
}""")
    diags = audit_mcp_file(cfg, runtime_checks=False, base_dir=tmp_path)
    assert [(d.rule_id, d.line) for d in diags] == [
        ("MCP011", line) for line in (6, 8, 10, 11, 18)
    ]
    assert all("private-value" not in d.message for d in diags)
