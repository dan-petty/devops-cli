# Design: Find superseded ADR citations in k8s and the docs (#8552)

## Decisions

- **Widened roots and `.conf` suffix**: Scan `src`, `tests`, `.github`, `k8s/devops`, `docs` (excluding `docs/adr`), `.agents/skills`, `k8s/README.md`, and root `*.md` files (excluding `CHANGELOG.md`), matching `.py`, `.md`, `.yml`, `.yaml`, and `.conf`.
- **Per-(file, record) history exceptions**: Store genuine historical citations in `_HISTORY_EXCEPTIONS` keyed by `(relative_path, adr_number)` with a reason string, so other superseded citations in the same file still fail and edits above the line do not break the exception.
- **Skill root parity**: Mirror the `.agents/skills/ask-jev/SKILL.md` citation update in `.claude/skills/ask-jev/SKILL.md` and `.kilocode/skills/ask-jev/SKILL.md` so `tests/invariants/test_skills.py` stays green.
