"""Diagnostic rule registry for mcp-skill-doctor (MCP001-MCP011, SKL001-SKL009)."""

from __future__ import annotations

from typing import Dict, List, Optional

from .models import RuleDefinition, Severity

_RULE_LIST: List[RuleDefinition] = [
    RuleDefinition(
        rule_id="MCP001",
        severity=Severity.ERROR,
        category="mcp",
        title="Invalid JSON syntax",
        description="MCP configuration file cannot be parsed as valid JSON.",
        help_text="Fix the JSON syntax error (check trailing commas, quotes, or brackets) at the reported line and column.",
    ),
    RuleDefinition(
        rule_id="MCP002",
        severity=Severity.ERROR,
        category="mcp",
        title="Missing or invalid servers container",
        description="MCP configuration root must be a JSON object containing a 'mcpServers' or 'servers' object.",
        help_text="Add a top-level 'mcpServers' (or 'servers' for VS Code) JSON object mapping server names to configurations.",
    ),
    RuleDefinition(
        rule_id="MCP003",
        severity=Severity.ERROR,
        category="mcp",
        title="Missing server transport",
        description="MCP server entry defines neither a non-empty 'command' (stdio) nor a non-empty 'url' (HTTP/SSE).",
        help_text="Provide either 'command' (for local stdio servers) or 'url' (for remote HTTP/SSE servers).",
    ),
    RuleDefinition(
        rule_id="MCP004",
        severity=Severity.ERROR,
        category="mcp",
        title="Hardcoded secret or credential",
        description="A literal API key, bearer token, password, or credential was detected in server env, args, headers, or url.",
        help_text="Replace hardcoded secrets with environment variable references such as '${API_TOKEN}' or secret inputs.",
    ),
    RuleDefinition(
        rule_id="MCP005",
        severity=Severity.WARNING,
        category="mcp",
        title="Command binary missing from PATH or disk",
        description="Configured server 'command' executable was not found on PATH or at the specified path when runtime checks are enabled.",
        help_text="Install the required runtime/binary, verify PATH, or pass '--no-runtime-checks' for offline CI linting.",
    ),
    RuleDefinition(
        rule_id="MCP006",
        severity=Severity.ERROR,
        category="mcp",
        title="Local script path in args missing on disk",
        description="A local script or file path referenced in server 'args' does not exist on disk.",
        help_text="Verify the script path exists relative to the config directory or update the argument path.",
    ),
    RuleDefinition(
        rule_id="MCP007",
        severity=Severity.ERROR,
        category="mcp",
        title="Conflicting transport or empty server block",
        description="Server entry is empty ({}) or defines both 'command' and 'url' simultaneously.",
        help_text="Remove empty server stubs and configure only one transport ('command' OR 'url') per server entry.",
    ),
    RuleDefinition(
        rule_id="MCP008",
        severity=Severity.WARNING,
        category="mcp",
        title="Placeholder or empty sensitive value",
        description="A sensitive env var or header uses an empty string or unresolved placeholder (e.g. REPLACE_ME, YOUR_API_KEY, <TOKEN>).",
        help_text="Use an environment variable reference like '${VAR_NAME}' or populate the runtime environment cleanly.",
    ),
    RuleDefinition(
        rule_id="MCP009",
        severity=Severity.WARNING,
        category="mcp",
        title="Non-portable relative path",
        description="Server 'command' or 'args' contains a relative file path that depends on the MCP host working directory.",
        help_text="Use a package runner (e.g. 'python -m ...', 'npx'), a '${workspaceFolder}/...' variable, or a portable path.",
    ),
    RuleDefinition(
        rule_id="MCP010",
        severity=Severity.WARNING,
        category="mcp",
        title="Insecure HTTP URL or risky shell invocation",
        description="Server uses unencrypted non-localhost 'http://' transport or invokes a shell with inline command execution.",
        help_text="Use 'https://' for remote endpoints (localhost excepted) and invoke the target binary directly without a shell wrapper.",
    ),
    RuleDefinition(
        rule_id="MCP011",
        severity=Severity.ERROR,
        category="mcp",
        title="Non-string server argument or value",
        description="Each argument and each environment or header value must be a string.",
        help_text="Use JSON strings for entries in 'args', 'env' and 'headers'.",
    ),
    RuleDefinition(
        rule_id="SKL001",
        severity=Severity.ERROR,
        category="skill",
        title="Missing YAML frontmatter",
        description="SKILL.md does not begin with a valid, closed YAML frontmatter block delimited by '---'.",
        help_text="Add YAML frontmatter at the top of SKILL.md delimited by '---' lines containing 'name' and 'description'.",
    ),
    RuleDefinition(
        rule_id="SKL002",
        severity=Severity.ERROR,
        category="skill",
        title="Missing required name or description",
        description="SKILL.md YAML frontmatter is missing a non-empty 'name' or 'description' field.",
        help_text="Ensure both 'name' and 'description' keys are present and non-empty in the YAML frontmatter.",
    ),
    RuleDefinition(
        rule_id="SKL003",
        severity=Severity.ERROR,
        category="skill",
        title="Invalid skill name slug",
        description="Skill 'name' must be lowercase alphanumeric words separated by single hyphens (1-64 characters).",
        help_text="Use a valid lowercase kebab-case slug matching '^[a-z0-9]+(?:-[a-z0-9]+)*$' (for example, 'repo-auditor').",
    ),
    RuleDefinition(
        rule_id="SKL004",
        severity=Severity.WARNING,
        category="skill",
        title="Name mismatch with parent directory",
        description="Skill 'name' in frontmatter does not match its parent folder name.",
        help_text="Rename either the parent directory or frontmatter 'name' so they match exactly.",
    ),
    RuleDefinition(
        rule_id="SKL005",
        severity=Severity.WARNING,
        category="skill",
        title="Description length out of bounds",
        description="Skill 'description' is shorter than 20 characters or longer than 1024 characters.",
        help_text="Write a concise, trigger-ready description between 20 and 1024 characters explaining when to use the skill.",
    ),
    RuleDefinition(
        rule_id="SKL006",
        severity=Severity.WARNING,
        category="skill",
        title="Broken relative markdown link",
        description="A relative Markdown link or image target in SKILL.md does not resolve to an existing file on disk.",
        help_text="Fix the relative link path or add the referenced file inside the skill directory.",
    ),
    RuleDefinition(
        rule_id="SKL007",
        severity=Severity.WARNING,
        category="skill",
        title="Hardcoded user-home absolute path",
        description="SKILL.md contains an absolute user-home path (such as <drive>:\\Users\\..., /Users/..., or /home/...).",
        help_text="Replace user-specific absolute paths with relative paths or documented environment placeholders.",
    ),
    RuleDefinition(
        rule_id="SKL008",
        severity=Severity.ERROR,
        category="skill",
        title="Hardcoded secret in skill markdown",
        description="SKILL.md contains a hardcoded API key, token, private key, or secret assignment.",
        help_text="Remove real or hardcoded credentials and replace them with clear placeholders like '<YOUR_API_KEY>' or '$API_KEY'.",
    ),
    RuleDefinition(
        rule_id="SKL009",
        severity=Severity.INFO,
        category="skill",
        title="Oversized SKILL.md (progressive disclosure advisory)",
        description="SKILL.md exceeds 500 lines or 20 KB, which can bloat agent context windows.",
        help_text="Keep SKILL.md focused on core workflow instructions and move bulky guides into 'references/' files.",
    ),
]

RULES: Dict[str, RuleDefinition] = {rule.rule_id: rule for rule in _RULE_LIST}


def get_rule(rule_id: str) -> Optional[RuleDefinition]:
    """Look up a rule definition by its ID (case-insensitive)."""
    return RULES.get(rule_id.strip().upper())


def list_rules(category: Optional[str] = None) -> List[RuleDefinition]:
    """Return rules in canonical order, optionally filtered by category ('mcp' or 'skill')."""
    if category is None:
        return list(_RULE_LIST)
    normalized = category.strip().lower()
    return [rule for rule in _RULE_LIST if rule.category == normalized]
