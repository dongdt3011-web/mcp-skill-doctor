---
name: repo-auditor
description: >
  Audits repository configuration files, documentation links, and workspace hygiene
  before opening pull requests or publishing releases.
---

# Repository Auditor

Use this skill when validating configuration portability, environment references, and
documentation links across a repository.

## Workflow

1. Review the [Audit Checklist](references/checklist.md) before running automated checks.
2. Confirm environment variables use `${VAR_NAME}` references rather than literal secrets.
3. Verify all relative markdown links resolve to existing files in the repository.
