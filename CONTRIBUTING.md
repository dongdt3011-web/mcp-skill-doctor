# Contributing to mcp-skill-doctor

Thank you for your interest in contributing to **mcp-skill-doctor**. All contributions—bug reports, rule suggestions, documentation improvements, and pull requests—are welcome.

## Design Principles

1. **Zero runtime dependencies**: The package must continue to run on pure Python (>= 3.9) standard library only (`dependencies = []` in `pyproject.toml`).
2. **Safe static inspection**: `mcp-skill-doctor` inspects MCP JSON configs and `SKILL.md` files without executing servers or external scripts.
3. **Clear, actionable diagnostics**: Every rule should explain *what* failed, *where* (file and line when available), and *how* to fix it.

## Local Development Setup

```bash
git clone https://github.com/dongdt3011-web/mcp-skill-doctor.git
cd mcp-skill-doctor
python -m venv .venv
```

Activate your virtual environment and install in editable mode with `pytest`:

```bash
# Linux / macOS
source .venv/bin/activate
pip install -e . pytest

# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -e . pytest
```

Alternatively, run directly from `src/` without installing:

```powershell
$env:PYTHONPATH = "src"
python -m pytest -v
python -m mcp_skill_doctor scan . --no-runtime-checks
```

## Verification Before Opening a PR

Run the full test suite and workspace self-checks:

```bash
python -m pytest -v
python -m mcp_skill_doctor scan examples/valid-workspace --no-runtime-checks
python -m mcp_skill_doctor scan examples/broken-workspace --no-runtime-checks
python -m mcp_skill_doctor scan . --no-runtime-checks
```

Expected exit codes:
- `examples/valid-workspace`: `0`
- `examples/broken-workspace`: `1` (demonstrates detected MCP and SKILL diagnostics)
- Repository root (`.`): `0` (`.mcp-doctor.json` excludes `examples/broken-workspace`)

## Adding or Modifying Rules

1. Add or update the rule definition in `src/mcp_skill_doctor/rules.py` (`MCPxxx` for MCP configs, `SKLxxx` for Agent Skills).
2. Implement detection in `src/mcp_skill_doctor/mcp_auditor.py` or `src/mcp_skill_doctor/skill_auditor.py`.
3. Add unit tests covering both positive detections and non-triggering edge cases in `tests/`.
4. **Never commit real credentials or user-specific home paths** in tests or fixtures. When testing secret detection rules, construct synthetic token strings dynamically in Python test code so static scanners and push protection do not flag literal prefixes.
5. Update `README.md` and `CHANGELOG.md` when adding rules or changing CLI behavior.

## Issues & Pull Requests

- Use the [Bug Report](.github/ISSUE_TEMPLATE/bug_report.yml) or [Feature Request](.github/ISSUE_TEMPLATE/feature_request.yml) issue forms when filing issues.
- Redact secrets, internal hostnames, and personal paths before pasting logs or config snippets.
- Keep pull requests focused and complete the checklist in `.github/PULL_REQUEST_TEMPLATE.md`.

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
