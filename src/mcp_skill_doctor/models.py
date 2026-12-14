"""Core data models for mcp-skill-doctor diagnostics and reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Union


class Severity(str, Enum):
    """Diagnostic severity levels."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"

    @property
    def rank(self) -> int:
        """Numeric severity rank (higher is more severe)."""
        return {
            Severity.INFO: 1,
            Severity.WARNING: 2,
            Severity.ERROR: 3,
        }[self]

    @property
    def sarif_level(self) -> str:
        """SARIF 2.1.0 level mapping."""
        return {
            Severity.ERROR: "error",
            Severity.WARNING: "warning",
            Severity.INFO: "note",
        }[self]

    @classmethod
    def from_str(cls, value: str) -> "Severity":
        """Parse severity from case-insensitive string."""
        normalized = value.strip().lower()
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(f"Unsupported severity: {value!r}")


@dataclass(frozen=True)
class RuleDefinition:
    """Metadata and remediation guidance for a single diagnostic rule."""

    rule_id: str
    severity: Severity
    category: str
    title: str
    description: str
    help_text: str

    def to_dict(self) -> Dict[str, Any]:
        """Serialize rule metadata into a JSON-compatible dictionary."""
        return {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "category": self.category,
            "title": self.title,
            "description": self.description,
            "help_text": self.help_text,
        }


@dataclass
class Diagnostic:
    """A single finding emitted during an MCP or Skill scan."""

    rule_id: str
    severity: Severity
    category: str
    message: str
    path: str
    line: Optional[int] = None
    suggestion: Optional[str] = None
    column: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize diagnostic into a JSON-compatible dictionary."""
        payload: Dict[str, Any] = {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "category": self.category,
            "message": self.message,
            "path": self.path,
            "line": self.line,
            "suggestion": self.suggestion,
        }
        if self.column is not None:
            payload["column"] = self.column
        return payload


@dataclass
class ScanReport:
    """Aggregated scan results across MCP config and SKILL.md targets."""

    diagnostics: List[Diagnostic] = field(default_factory=list)
    scanned_files: List[str] = field(default_factory=list)
    mcp_files_scanned: int = 0
    skill_files_scanned: int = 0
    target_paths: List[str] = field(default_factory=list)
    ignored_rules: List[str] = field(default_factory=list)
    runtime_checks_enabled: bool = True

    @property
    def error_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity == Severity.WARNING)

    @property
    def info_count(self) -> int:
        return sum(1 for d in self.diagnostics if d.severity == Severity.INFO)

    @property
    def total_count(self) -> int:
        return len(self.diagnostics)

    def counts_by_severity(self) -> Dict[str, int]:
        """Return severity counts keyed by severity name."""
        return {
            "error": self.error_count,
            "warning": self.warning_count,
            "info": self.info_count,
        }

    def sorted_diagnostics(self) -> List[Diagnostic]:
        """Return diagnostics sorted deterministically by severity, path, line, rule_id."""
        return sorted(
            self.diagnostics,
            key=lambda d: (
                -d.severity.rank,
                d.path,
                d.line if d.line is not None else 0,
                d.column if d.column is not None else 0,
                d.rule_id,
                d.message,
            ),
        )

    def has_failures(self, fail_on: Union[Severity, str] = Severity.ERROR) -> bool:
        """Return True if any diagnostic meets or exceeds fail_on threshold."""
        threshold = fail_on if isinstance(fail_on, Severity) else Severity.from_str(fail_on)
        return any(d.severity.rank >= threshold.rank for d in self.diagnostics)

    def to_dict(self, fail_on: Union[Severity, str] = Severity.ERROR) -> Dict[str, Any]:
        """Serialize scan report into a JSON-compatible dictionary."""
        threshold = fail_on if isinstance(fail_on, Severity) else Severity.from_str(fail_on)
        sorted_diags = self.sorted_diagnostics()
        return {
            "mcp_files_scanned": self.mcp_files_scanned,
            "skill_files_scanned": self.skill_files_scanned,
            "files_scanned": len(self.scanned_files),
            "scanned_files": list(self.scanned_files),
            "runtime_checks_enabled": self.runtime_checks_enabled,
            "ignored_rules": list(self.ignored_rules),
            "summary": {
                "errors": self.error_count,
                "warnings": self.warning_count,
                "info": self.info_count,
                "total": self.total_count,
                "fail_on": threshold.value,
                "passed": not self.has_failures(threshold),
            },
            "diagnostics": [d.to_dict() for d in sorted_diags],
        }
