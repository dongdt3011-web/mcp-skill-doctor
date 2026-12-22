# mcp-skill-doctor

**Zero-dependency Python CLI and library that diagnoses, lints, and audits Model Context Protocol (MCP) server configurations and Agent Skills (`SKILL.md`) across 19 built-in rules — catching leaked secrets, broken paths, invalid frontmatter, and risky transports locally or in CI.**

![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Dependencies: Zero (stdlib only)](https://img.shields.io/badge/dependencies-zero%20(stdlib)-blue)
![Output: text | JSON | SARIF 2.1.0](https://img.shields.io/badge/output-text%20%7C%20JSON%20%7C%20SARIF%202.1.0-orange)

---

## Why `mcp-skill-doctor`?

Teams adopting MCP servers and Agent Skills (`SKILL.md`) repeatedly hit the same silent failures:
- **Accidental credential leaks** inside `mcp.json`, `claude_desktop_config.json`, or `SKILL.md` examples (`MCP004`, `SKL008`)
- **Broken environments** from missing binaries on `PATH`, missing local scripts, or hardcoded user-home paths (`MCP005`, `MCP006`, `MCP009`, `SKL007`)
- **Invalid server transports or skill metadata** that fail at runtime or degrade agent skill triggering (`MCP001`–`MCP003`, `MCP007`, `SKL001`–`SKL006`, `SKL009`)

`mcp-skill-doctor` runs purely on the Python standard library (`>= 3.9`), executes **no** MCP servers or skill scripts, and emits terminal **text**, **JSON**, or **SARIF 2.1.0** for GitHub Code Scanning.

---

## Quick Start

```bash
pip install -e .                       # or: pip install mcp-skill-doctor (once published)
mcp-skill-doctor scan .                # auto-discovers MCP configs & SKILL.md files
mcp-skill-doctor scan . --format sarif > results.sarif
```

Running directly from source without installing:

```bash
PYTHONPATH=src python -m mcp_skill_doctor scan examples/valid-workspace --no-runtime-checks
```

*(Windows PowerShell: `$env:PYTHONPATH="src"; python -m mcp_skill_doctor scan examples/valid-workspace --no-runtime-checks`)*

---

## Sample Output

Running against the intentionally broken fixture workspace (`examples/broken-workspace`) exits with code `1` and pinpoints file paths, line numbers, severities, and remediation hints:

```text
$ python -m mcp_skill_doctor scan examples/broken-workspace --no-runtime-checks
mcp-skill-doctor v0.1.1
Scanned 2 file(s) (1 MCP config(s), 1 SKILL.md)

[ERROR] MCP004 examples/broken-workspace/.mcp.json:11
  Server 'demo-runner' hardcodes sensitive env 'API_SECRET'.
  -> Replace hardcoded secrets with environment variable references such as '${API_TOKEN}' or secret inputs.

[ERROR] MCP007 examples/broken-workspace/.mcp.json:17
  Server 'empty-stub' has an empty configuration block ({}).
  -> Remove empty server stubs and configure only one transport ('command' OR 'url') per server entry.

[ERROR] MCP007 examples/broken-workspace/.mcp.json:20
  Server 'conflicted-server' defines both 'command' and 'url'; specify only one transport.
  -> Remove empty server stubs and configure only one transport ('command' OR 'url') per server entry.

[ERROR] MCP003 examples/broken-workspace/.mcp.json:22
  Server 'missing-transport' is missing both 'command' and 'url'.
  -> Provide either 'command' (for local stdio servers) or 'url' (for remote HTTP/SSE servers).

[ERROR] SKL003 examples/broken-workspace/skills/Broken_Skill/SKILL.md:2
  Skill name 'Broken_Skill_Name' is not a valid lowercase kebab-case slug (1-64 chars).
  -> Use a valid lowercase kebab-case slug matching '^[a-z0-9]+(?:-[a-z0-9]+)*$' (for example, 'repo-auditor').

[ERROR] SKL008 examples/broken-workspace/skills/Broken_Skill/SKILL.md:10
  Hardcoded secret assignment for 'API_SECRET' detected in SKILL.md.
  -> Remove real or hardcoded credentials and replace them with clear placeholders like '<YOUR_API_KEY>' or '$API_KEY'.

[WARNING] MCP010 examples/broken-workspace/.mcp.json:4
  Server 'demo-runner' uses risky shell command invocation ('bash').
  -> Use 'https://' for remote endpoints (localhost excepted) and invoke the target binary directly without a shell wrapper.

[WARNING] MCP009 examples/broken-workspace/.mcp.json:7
  Server 'demo-runner' uses non-portable relative path './scripts/sync_runner.py' in 'args'.
  -> Use a package runner (e.g. 'python -m ...', 'npx'), a '${workspaceFolder}/...' variable, or a portable path.

[WARNING] MCP008 examples/broken-workspace/.mcp.json:10
  Server 'demo-runner' uses empty or placeholder value for sensitive env 'OPENAI_API_KEY'.
  -> Use an environment variable reference like '${VAR_NAME}' or populate the runtime environment cleanly.

[WARNING] MCP010 examples/broken-workspace/.mcp.json:15
  Server 'staging-sse' uses insecure non-localhost HTTP URL 'http://staging-mcp.example.com/sse'.
  -> Use 'https://' for remote endpoints (localhost excepted) and invoke the target binary directly without a shell wrapper.

[WARNING] SKL004 examples/broken-workspace/skills/Broken_Skill/SKILL.md:2
  Skill name 'Broken_Skill_Name' does not match parent directory 'Broken_Skill'.
  -> Rename either the parent directory or frontmatter 'name' so they match exactly.

[WARNING] SKL005 examples/broken-workspace/skills/Broken_Skill/SKILL.md:3
  Skill description is too short (9 chars; minimum 20).
  -> Write a concise, trigger-ready description between 20 and 1024 characters explaining when to use the skill.

[WARNING] SKL006 examples/broken-workspace/skills/Broken_Skill/SKILL.md:8
  Broken relative markdown link target 'references/missing-runbook.md' (file not found).
  -> Fix the relative link path or add the referenced file inside the skill directory.

[WARNING] SKL007 examples/broken-workspace/skills/Broken_Skill/SKILL.md:9
  Hardcoded user-home absolute path '/home/example-dev/workspace/scripts/bootstrap.sh' reduces portability.
  -> Replace user-specific absolute paths with relative paths or documented environment placeholders.

Summary: 6 error(s), 8 warning(s), 0 info(s) across 2 file(s) - FAILED (fail-on: error)
```

---

## Diagnostic Rules (19 Built-In)

Run `mcp-skill-doctor rules` (or `mcp-skill-doctor rules --format json`) to inspect all rules locally.

### MCP Configuration Rules (`MCP001`–`MCP010`)

| Rule ID | Severity | Category | Summary |
| ------- | -------- | -------- | ------- |
| `MCP001` | `error` | `mcp` | Unreadable config or invalid JSON or YAML syntax (with line and column) |
| `MCP002` | `error` | `mcp` | Missing or invalid servers container (`mcpServers` / `servers`) |
| `MCP003` | `error` | `mcp` | Missing server transport (`command` and `url`) |
| `MCP004` | `error` | `mcp` | Hardcoded secret or credential (`env`, `args`, `headers`, `url`) |
| `MCP005` | `warning` | `mcp` | Command binary missing from `PATH` or disk (runtime check) |
| `MCP006` | `error` | `mcp` | Local script path in `args` missing on disk (runtime check) |
| `MCP007` | `error` | `mcp` | Conflicting transport (`command` + `url`) or empty server block (`{}`) |
| `MCP008` | `warning` | `mcp` | Placeholder or empty sensitive value (`REPLACE_ME`, `YOUR_API_KEY`, `<TOKEN>`) |
| `MCP009` | `warning` | `mcp` | Non-portable relative path in `command` or `args` |
| `MCP010` | `warning` | `mcp` | Insecure non-localhost `http://` URL or risky shell invocation |

### Agent Skill Rules (`SKL001`–`SKL009`)

| Rule ID | Severity | Category | Summary |
| ------- | -------- | -------- | ------- |
| `SKL001` | `error` | `skill` | Missing or unclosed YAML frontmatter |
| `SKL002` | `error` | `skill` | Missing required `name` or `description` |
| `SKL003` | `error` | `skill` | Invalid skill `name` slug (`^[a-z0-9]+(?:-[a-z0-9]+)*$`, 1–64 chars) |
| `SKL004` | `warning` | `skill` | Name mismatch with parent directory |
| `SKL005` | `warning` | `skill` | Description length out of bounds (`<20` or `>1024` chars) |
| `SKL006` | `warning` | `skill` | Broken relative markdown link |
| `SKL007` | `warning` | `skill` | Hardcoded user-home absolute path (`<drive>:\Users\...`, `/Users/...`, `/home/...`) |
| `SKL008` | `error` | `skill` | Hardcoded secret in skill markdown |
| `SKL009` | `info` | `skill` | Oversized `SKILL.md` (`>500` lines or `>20KB` progressive disclosure advisory) |

---

## CLI Reference

### Commands & Flags

- **`mcp-skill-doctor [--version]`** — Print version (`mcp-skill-doctor 0.1.1`).
- **`mcp-skill-doctor scan [paths ...]`** — Scan files or directories (default: `.`).
  - `--format {text,json,sarif}` — Output format (default: `text`).
  - `--fail-on {error,warning}` — Minimum diagnostic severity that returns exit code `1` (default: `error`).
  - `--ignore RULE1,RULE2` — Comma-separated rule IDs to suppress (repeatable).
  - `--config FILE` — Path to `.mcp-doctor.json` (auto-discovered from target root / cwd when omitted).
  - `--no-runtime-checks` — Skip `PATH` and local script existence checks (`MCP005`, `MCP006`) for offline CI linting.
  - `--only {mcp,skills}` — Restrict scan to only MCP config files or only `SKILL.md` files.
- **`mcp-skill-doctor rules [--format {text,json}]`** — List all 19 built-in rules (default: `text`).
- **`mcp-skill-doctor init-config [--output OUTPUT] [--force]`** — Create a starter `.mcp-doctor.json` file (default output: `.mcp-doctor.json`).

### Exit Codes

| Code | Meaning |
| ---- | ------- |
| `0` | Scan completed with zero findings at or above `--fail-on` (or `rules` / `init-config` / `--version` succeeded) |
| `1` | One or more diagnostics reached or exceeded `--fail-on` |
| `2` | Invalid CLI usage, missing target path, or invalid config file |

### Auto-Discovery & Configuration (`.mcp-doctor.json`)

When scanning directories, `mcp-skill-doctor` automatically skips `.git`, `node_modules`, `.venv`, and `__pycache__`, and discovers:
- **MCP configs**: `mcp.json`, `.mcp.json`, `mcp_config.json`, `claude_desktop_config.json` (including nested paths such as `.cursor/mcp.json` and `.vscode/mcp.json`); YAML files named `mcp.yaml` or `mcp.yml`
- **Agent Skills**: `SKILL.md`

YAML inventories use the same `mcpServers` or `servers` root as JSON. The built-in parser supports
one block-style document with nested mappings, scalar lists (block or inline),
plain or quoted scalars, and comments. Use JSON for configs requiring anchors,
aliases, tags, multiline scalars, or nonempty inline mappings.

~~~yaml
mcpServers:
  inventory:
    command: uvx
    args: ["--from", "sample-inventory", "inventory-mcp"]
  remote:
    url: https://example.com/mcp
~~~

You can generate a starter config with `mcp-skill-doctor init-config`:

```json
{
  "exclude": [
    "examples/broken-workspace"
  ],
  "ignore": [],
  "fail_on": "error",
  "runtime_checks": true
}
```

*(Note: CLI flags such as `--ignore`, `--fail-on`, and `--no-runtime-checks` merge with or override `.mcp-doctor.json` settings.)*

---

## SARIF 2.1.0 & GitHub Actions CI Integration

Generate a standard SARIF 2.1.0 document for GitHub Code Scanning or CI artifacts:

```bash
mcp-skill-doctor scan . --no-runtime-checks --format sarif > mcp-skill-doctor.sarif
```

A ready-to-use GitHub Actions workflow template (testing across Python `3.9`–`3.13`, running dogfood self-scans, and generating/uploading SARIF 2.1.0 output) is provided in [`docs/ci-workflow.yml`](docs/ci-workflow.yml).

To activate GitHub Actions in a fork or repository with a token carrying `workflow` scope:

```bash
gh auth refresh -s workflow
mkdir -p .github/workflows
git mv docs/ci-workflow.yml .github/workflows/ci.yml
git commit -m "ci: enable GitHub Actions workflow"
git push
```

---

## Pre-commit hook

Install [pre-commit](https://pre-commit.com/#install), then add this entry to
`.pre-commit-config.yaml` in your project. Pin `v0.1.1` (or a newer release tag /
commit SHA that includes `.pre-commit-hooks.yaml`):

```yaml
repos:
  - repo: https://github.com/dongdt3011-web/mcp-skill-doctor
    rev: v0.1.1
    hooks:
      - id: mcp-skill-doctor
```

Run `pre-commit install` to enable it for future commits, or use
`pre-commit run mcp-skill-doctor --all-files` for an initial check. The hook
runs a workspace scan when a staged MCP JSON or YAML file or `SKILL.md` matches the
hook filter. It respects the workspace's `.mcp-doctor.json` configuration and
skips runtime checks, so the configured MCP commands need not be installed.

## Development & Testing

```bash
PYTHONPATH=src python -m pytest -v
PYTHONPATH=src python -m mcp_skill_doctor scan . --no-runtime-checks
```

The repository includes 42 unit tests covering YAML frontmatter parsing, MCP config auditing, `SKILL.md` auditing, text/JSON/SARIF 2.1.0 reporters, CLI configuration/exit-code handling, and `pre-commit` manifest compatibility.

---

## Project Links

- **Roadmap (Issue #1)**: <https://github.com/dongdt3011-web/mcp-skill-doctor/issues/1>
- **Contributing Guide**: [CONTRIBUTING.md](CONTRIBUTING.md)
- **Security Policy**: [SECURITY.md](SECURITY.md)
- **Changelog**: [CHANGELOG.md](CHANGELOG.md)
- **License**: [MIT License](LICENSE)
