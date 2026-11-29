# Proposal: #7226

## Why
The agent pull request life cycle currently spans five documents (`AGENTS.md`, `CONTRIBUTING.md`, `docs/SDLC.md`, `docs/ROUTINE_TASKS.md`, and `devops-pr-ci/SKILL.md`) with contradictions around Copilot gates, done state, and final reporting, while `docs/SDLC.md` Phase 6 contains multi-thousand-character lines (#7226).

## What Changes
- Consolidate the canonical pull request life cycle text in `CONTRIBUTING.md` (`### Pull Request Life Cycle`), including explicit one-sentence Done and Final Report definitions.
- Link `AGENTS.md` rule 6, `docs/SDLC.md` Phase 6, `docs/ROUTINE_TASKS.md`, and all three identical copies of `devops-pr-ci/SKILL.md` to `CONTRIBUTING.md#pull-request-life-cycle`.
- Remove cancelled `'Post-Ready Copilot Monitoring'` and `'Copilot Gate'` prose from `docs/SDLC.md` and wrap long Phase 6 lines into list items.
- Add offline invariant tests in `tests/invariants/test_pr_lifecycle_docs.py`.

## Capabilities

### New Capabilities
- `pr-lifecycle-docs`: keeps one canonical pull request life cycle section in `CONTRIBUTING.md` and enforces cross-links, removal of cancelled Copilot gate text, wrapped Phase 6 lines, and synchronized `devops-pr-ci` skill copies.

## Impact
- `CONTRIBUTING.md`, `AGENTS.md`, `docs/SDLC.md`, `docs/ROUTINE_TASKS.md`
- `.agents/skills/devops-pr-ci/SKILL.md`, `.claude/skills/devops-pr-ci/SKILL.md`, `.kilocode/skills/devops-pr-ci/SKILL.md`
- `tests/invariants/test_pr_lifecycle_docs.py`

## Feasibility
Confirmed directly in `AGENTS.md:12`, `CONTRIBUTING.md:162-167`, `docs/SDLC.md:323-377`, `docs/ROUTINE_TASKS.md:38-41,173-174`, and `tests/invariants/test_skills.py`. Documentation and invariant test change only.

## Existing Tool Considered
No open tool covers repository-specific Markdown consolidation; documentation edits and offline invariant tests only.
