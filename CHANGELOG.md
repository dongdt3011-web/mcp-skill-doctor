# Changelog

All notable changes to **mcp-skill-doctor** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Discover and audit block-style MCP YAML inventories with line-specific diagnostics and no runtime dependencies.

## [0.1.1] - 2026-12-16

### Added
- Static `pre-commit` hook definition in `.pre-commit-hooks.yaml` running `mcp-skill-doctor scan --no-runtime-checks` on MCP config and `SKILL.md` changes (PR #5, closes #4 — thanks @hub-mayank).
- Pre-commit setup documentation in `README.md` pinned to `v0.1.1`.
- Stdlib-only pre-commit manifest compatibility test in `tests/test_pre_commit.py` (42 total unit tests).

## [0.1.0] - 2026-12-14

### Added
- **Zero-dependency Python package & CLI** (`requires-python >= 3.9`, `dependencies = []`), exposing both the `mcp-skill-doctor` console script and `python -m mcp_skill_doctor`.
- **19 diagnostic rules**:
  - MCP configuration rules (`MCP001`–`MCP010`): JSON syntax with line/column reporting, container structure validation, transport presence/conflict detection, hardcoded secret detection, optional runtime `PATH` and local script existence checks, placeholder detection, relative path warnings, and insecure HTTP / shell wrapper warnings.
  - Agent Skill (`SKILL.md`) rules (`SKL001`–`SKL009`): pure-stdlib YAML frontmatter parsing (quoted strings, folded `>`/`>-` and literal `|` multiline blocks), required `name`/`description` checks, kebab-case slug and parent-folder matching, description length bounds, broken relative Markdown link checks, user-home absolute path detection, hardcoded secret detection, and progressive disclosure size advisories.
- **Auto-discovery** for common MCP config files (`mcp.json`, `.mcp.json`, `mcp_config.json`, `claude_desktop_config.json`, `.cursor/mcp.json`, `.vscode/mcp.json`) and `SKILL.md` files.
- **CLI subcommands & options**:
  - `scan [paths ...]` with `--format {text,json,sarif}`, `--fail-on {error,warning}`, `--ignore RULE1,RULE2`, `--config FILE`, `--no-runtime-checks`, and `--only {mcp,skills}`.
  - `rules [--format {text,json}]` to inspect all registered rules.
  - `init-config [--output OUTPUT] [--force]` to scaffold `.mcp-doctor.json`.
  - `--version` flag and deterministic exit codes (`0` pass, `1` findings >= `--fail-on`, `2` CLI/path/config error).
- **SARIF 2.1.0 reporter** alongside terminal `text` and `json` output formats.
- **Example workspaces & unit tests**: `examples/valid-workspace`, `examples/broken-workspace`, root `.mcp-doctor.json` dogfood configuration, and 41 unit tests across `tests/test_frontmatter.py`, `tests/test_mcp_auditor.py`, `tests/test_skill_auditor.py`, `tests/test_reporters.py`, and `tests/test_cli.py`.
- **Repository governance & CI template**: MIT `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `.gitignore`, GitHub issue/PR templates under `.github/`, and a Python `3.9`–`3.13` GitHub Actions workflow template at `docs/ci-workflow.yml`.
