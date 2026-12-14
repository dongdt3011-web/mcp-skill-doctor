"""Unit tests for pure-stdlib YAML frontmatter parser."""

from __future__ import annotations

from mcp_skill_doctor.frontmatter import parse_frontmatter


def test_parse_basic_frontmatter_and_line_numbers() -> None:
    content = (
        "---\n"
        "name: repo-auditor\n"
        "description: Validates repository configuration and markdown links.\n"
        "---\n"
        "# Heading\n"
        "Body text.\n"
    )
    res = parse_frontmatter(content)
    assert res.has_frontmatter is True
    assert res.closed is True
    assert res.data["name"] == "repo-auditor"
    assert res.data["description"] == "Validates repository configuration and markdown links."
    assert res.field_lines["name"] == 2
    assert res.field_lines["description"] == 3
    assert res.start_line == 1
    assert res.end_line == 4
    assert res.body_start_line == 5
    assert "# Heading" in res.body


def test_parse_quoted_strings_and_inline_comments() -> None:
    content = (
        "---\n"
        'name: "quoted-skill"  # comment after quote\n'
        "description: 'Handles C# and F# syntax: cleanly''s all'\n"
        'note: "line1\\nline2 \\"quoted\\""\n'
        "---\n"
    )
    res = parse_frontmatter(content)
    assert res.data["name"] == "quoted-skill"
    assert res.data["description"] == "Handles C# and F# syntax: cleanly's all"
    assert res.data["note"] == 'line1\nline2 "quoted"'


def test_parse_folded_multiline_blocks() -> None:
    content = (
        "---\n"
        "name: folded-skill\n"
        "description: >-\n"
        "  First folded sentence\n"
        "  continues cleanly.\n"
        "\n"
        "  Second paragraph here.\n"
        "summary: >\n"
        "  One line\n"
        "  two line\n"
        "---\n"
    )
    res = parse_frontmatter(content)
    assert res.data["description"] == "First folded sentence continues cleanly.\nSecond paragraph here."
    assert res.data["summary"] == "One line two line\n"
    assert res.field_lines["description"] == 3
    assert res.field_lines["summary"] == 8


def test_parse_literal_multiline_blocks() -> None:
    content = (
        "---\n"
        "name: literal-skill\n"
        "description: |\n"
        "  Line one\n"
        "  Line two\n"
        "trimmed: |-\n"
        "  Alpha\n"
        "  Beta\n"
        "---\n"
    )
    res = parse_frontmatter(content)
    assert res.data["description"] == "Line one\nLine two\n"
    assert res.data["trimmed"] == "Alpha\nBeta"


def test_missing_frontmatter() -> None:
    res = parse_frontmatter("# Skill Without Frontmatter\nSome instructions.\n")
    assert res.has_frontmatter is False
    assert res.closed is False
    assert res.data == {}


def test_unclosed_frontmatter() -> None:
    res = parse_frontmatter("---\nname: broken\ndescription: Missing closing marker.\n")
    assert res.has_frontmatter is True
    assert res.closed is False
    assert len(res.errors) == 1


def test_nested_mapping_lists_and_bom() -> None:
    content = (
        "\ufeff---\n"
        "name: meta-skill\n"
        "description: Skill using nested metadata and list fields.\n"
        "tags: [lint, mcp, skills]\n"
        "allowed-tools:\n"
        "  - Read\n"
        "  - Grep\n"
        "metadata:\n"
        "  author: maintainer\n"
        "  version: 1.0\n"
        "---\n"
        "Body\n"
    )
    res = parse_frontmatter(content)
    assert res.has_frontmatter is True
    assert res.closed is True
    assert res.data["tags"] == ["lint", "mcp", "skills"]
    assert res.data["allowed-tools"] == ["Read", "Grep"]
    assert res.data["metadata"] == {"author": "maintainer", "version": "1.0"}
