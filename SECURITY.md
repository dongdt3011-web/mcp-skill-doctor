# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report vulnerabilities privately through GitHub Security Advisories:

- https://github.com/dongdt3011-web/mcp-skill-doctor/security/advisories/new

When reporting, please include:
- A clear description of the vulnerability and potential impact
- Steps to reproduce or a minimal proof-of-concept configuration / `SKILL.md`
- Affected `mcp-skill-doctor` version and Python version
- Any suggested remediation, if known

You can expect an initial acknowledgment within 72 hours. Once confirmed, a fix will be prepared and coordinated before public disclosure.

## Security Model & Scope

- **Static-first analysis**: `mcp-skill-doctor` reads MCP configuration files (`mcp.json`, `.mcp.json`, etc.) and `SKILL.md` markdown files statically. It does **not** spawn MCP servers, execute skill scripts, or make outbound network requests.
- **Runtime path checks**: By default, `scan` checks whether configured local command binaries exist on `PATH` / disk (`MCP005`) without executing them. Pass `--no-runtime-checks` in untrusted or isolated CI environments to skip filesystem/PATH lookups for binaries.
- **Secret detection limits**: Built-in secret checks (`MCP004`, `SKL008`) help catch common hardcoded credentials and placeholder leaks early, but should complement—not replace—dedicated secret-scanning pipelines and credential rotation practices.
