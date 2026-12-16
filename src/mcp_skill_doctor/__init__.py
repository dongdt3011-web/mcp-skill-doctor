"""mcp-skill-doctor: Zero-dependency diagnostics for MCP server configs and Agent Skills."""

from __future__ import annotations

from .cli import scan_paths
from .frontmatter import FrontmatterResult, parse_frontmatter
from .mcp_auditor import audit_mcp_file, discover_mcp_configs
from .models import Diagnostic, RuleDefinition, ScanReport, Severity
from .reporters import format_report, render_json, render_sarif, render_text
from .rules import RULES, get_rule, list_rules
from .skill_auditor import audit_skill_file, discover_skill_files

__version__ = "0.1.1"

__all__ = [
    "__version__",
    "Diagnostic",
    "FrontmatterResult",
    "RULES",
    "RuleDefinition",
    "ScanReport",
    "Severity",
    "audit_mcp_file",
    "audit_skill_file",
    "discover_mcp_configs",
    "discover_skill_files",
    "format_report",
    "get_rule",
    "list_rules",
    "parse_frontmatter",
    "render_json",
    "render_sarif",
    "render_text",
    "scan_paths",
]
