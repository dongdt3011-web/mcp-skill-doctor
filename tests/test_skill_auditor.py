"""Unit tests for SKILL.md discovery and SKL001-SKL009 rules."""

from __future__ import annotations

from pathlib import Path

from mcp_skill_doctor.models import Severity
from mcp_skill_doctor.skill_auditor import audit_skill_file, discover_skill_files


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_valid_skill_produces_zero_diagnostics(tmp_path: Path) -> None:
    _write(tmp_path / "good-skill" / "references" / "guide.md", "# Guide\n")
    skill = _write(
        tmp_path / "good-skill" / "SKILL.md",
        (
            "---\n"
            "name: good-skill\n"
            "description: Checks repository configs and verifies documentation links.\n"
            "---\n\n"
            "Read the [Guide](references/guide.md) and [External](https://example.com).\n"
        ),
    )
    assert audit_skill_file(skill, base_dir=tmp_path) == []


def test_skl001_missing_and_unclosed_frontmatter(tmp_path: Path) -> None:
    missing = _write(tmp_path / "s1" / "SKILL.md", "# No Frontmatter\nBody text.\n")
    unclosed = _write(
        tmp_path / "s2" / "SKILL.md",
        "---\nname: s2\ndescription: Unclosed frontmatter block.\n",
    )
    assert [d.rule_id for d in audit_skill_file(missing, tmp_path)] == ["SKL001"]
    assert [d.rule_id for d in audit_skill_file(unclosed, tmp_path)] == ["SKL001"]


def test_skl002_missing_required_fields(tmp_path: Path) -> None:
    skill = _write(
        tmp_path / "missing-fields" / "SKILL.md",
        "---\nname: \n---\nBody.\n",
    )
    diags = audit_skill_file(skill, tmp_path)
    assert sorted(d.rule_id for d in diags) == ["SKL002", "SKL002"]


def test_skl003_invalid_slug(tmp_path: Path) -> None:
    skill = _write(
        tmp_path / "Invalid_Slug" / "SKILL.md",
        "---\nname: Invalid_Slug\ndescription: Validates project structures thoroughly.\n---\n",
    )
    diags = audit_skill_file(skill, tmp_path)
    assert [d.rule_id for d in diags] == ["SKL003"]


def test_skl004_parent_directory_mismatch(tmp_path: Path) -> None:
    skill = _write(
        tmp_path / "folder-one" / "SKILL.md",
        "---\nname: folder-two\ndescription: Validates project structures thoroughly.\n---\n",
    )
    diags = audit_skill_file(skill, tmp_path)
    assert [d.rule_id for d in diags] == ["SKL004"]


def test_skl005_description_too_short_and_too_long(tmp_path: Path) -> None:
    short_skill = _write(
        tmp_path / "short-desc" / "SKILL.md",
        "---\nname: short-desc\ndescription: Too short\n---\n",
    )
    long_desc = "word " * 220
    long_skill = _write(
        tmp_path / "long-desc" / "SKILL.md",
        f"---\nname: long-desc\ndescription: {long_desc}\n---\n",
    )
    assert [d.rule_id for d in audit_skill_file(short_skill, tmp_path)] == ["SKL005"]
    assert [d.rule_id for d in audit_skill_file(long_skill, tmp_path)] == ["SKL005"]


def test_skl006_broken_relative_links_and_ignores_code_and_anchors(tmp_path: Path) -> None:
    _write(tmp_path / "link-skill" / "references" / "ok.md", "# OK\n")
    skill = _write(
        tmp_path / "link-skill" / "SKILL.md",
        (
            "---\n"
            "name: link-skill\n"
            "description: Verifies markdown link resolution without false positives.\n"
            "---\n\n"
            "Valid: [OK](references/ok.md#top)\n"
            "Broken: [Missing](references/nope.md)\n"
            "Anchor: [Section](#section)\n"
            "Inline code ignored: `[Fake](missing-in-code.md)`\n\n"
            "```markdown\n"
            "[Example](missing-inside-fence.md)\n"
            "```\n"
        ),
    )
    diags = audit_skill_file(skill, tmp_path)
    assert [d.rule_id for d in diags] == ["SKL006"]
    assert diags[0].line == 7


def test_skl007_hardcoded_user_home_paths(tmp_path: Path) -> None:
    win_home = "C:" + "\\Users\\example-dev\\workspace\\tool.py"
    skill = _write(
        tmp_path / "home-paths" / "SKILL.md",
        (
            "---\n"
            "name: home-paths\n"
            "description: Checks detection of hardcoded OS user-home directory paths.\n"
            "---\n\n"
            f"- Linux: /home/example-dev/workspace\n"
            f"- macOS: /Users/example-dev/projects\n"
            f"- Windows: {win_home}\n"
        ),
    )
    diags = audit_skill_file(skill, tmp_path)
    assert [d.rule_id for d in diags] == ["SKL007", "SKL007", "SKL007"]


def test_skl008_hardcoded_secrets_and_safe_placeholders(tmp_path: Path) -> None:
    synthetic_gh = "ghp_" + "c" * 36
    synthetic_slack = "xox" + "b-" + "1234567890-abcdef"
    skill = _write(
        tmp_path / "secret-skill" / "SKILL.md",
        (
            "---\n"
            "name: secret-skill\n"
            "description: Audits markdown instructions for leaked credentials or API tokens.\n"
            "---\n\n"
            "```bash\n"
            f"export GITHUB_TOKEN={synthetic_gh}\n"
            f"export SLACK_TOKEN={synthetic_slack}\n"
            'API_SECRET="hardcoded-demo-value-1234567890"\n'
            "export SAFE_TOKEN=${SAFE_TOKEN}\n"
            "export PLACEHOLDER_KEY=<YOUR_API_KEY>\n"
            "```\n"
        ),
    )
    diags = audit_skill_file(skill, tmp_path)
    assert [d.rule_id for d in diags] == ["SKL008", "SKL008", "SKL008"]


def test_skl009_oversized_skill_advisory(tmp_path: Path) -> None:
    body_lines = "\n".join(f"Line {i}: concise operational instruction." for i in range(520))
    skill = _write(
        tmp_path / "huge-skill" / "SKILL.md",
        (
            "---\n"
            "name: huge-skill\n"
            "description: Triggers progressive disclosure advisory when file grows too large.\n"
            "---\n\n"
            + body_lines
            + "\n"
        ),
    )
    diags = audit_skill_file(skill, tmp_path)
    assert [d.rule_id for d in diags] == ["SKL009"]
    assert diags[0].severity == Severity.INFO


def test_discover_skill_files_skips_ignored_dirs(tmp_path: Path) -> None:
    _write(tmp_path / "skills" / "alpha" / "SKILL.md", "---\n")
    _write(tmp_path / ".git" / "SKILL.md", "---\n")
    _write(tmp_path / "node_modules" / "x" / "SKILL.md", "---\n")
    _write(tmp_path / ".venv" / "SKILL.md", "---\n")
    _write(tmp_path / "__pycache__" / "SKILL.md", "---\n")

    found = discover_skill_files([tmp_path], config_root=tmp_path)
    assert [p.relative_to(tmp_path).as_posix() for p in found] == ["skills/alpha/SKILL.md"]
