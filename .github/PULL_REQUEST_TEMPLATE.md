## Summary

<!-- Describe what this PR changes and why. -->

## Related Issue

<!-- Fixes #... -->

## Type of Change

- [ ] Bug fix
- [ ] New diagnostic rule (`MCPxxx` or `SKLxxx`)
- [ ] CLI / reporter / configuration improvement
- [ ] Documentation or CI update

## Checklist

- [ ] Runtime package remains zero-dependency (pure Python >= 3.9 stdlib only)
- [ ] `python -m pytest -v` passes with 0 failures
- [ ] `python -m mcp_skill_doctor scan . --no-runtime-checks` exits with code `0`
- [ ] Test fixtures contain no real secrets or user-specific home paths
- [ ] Updated `README.md` / `CHANGELOG.md` if CLI flags, output format, or rules changed
