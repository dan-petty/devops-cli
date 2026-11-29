# Design

## Decisions
- Place the single canonical pull request life cycle under `### Pull Request Life Cycle` in `CONTRIBUTING.md` Section 4 and have `AGENTS.md`, `docs/SDLC.md`, `docs/ROUTINE_TASKS.md`, and the three copies of `devops-pr-ci/SKILL.md` link to `#pull-request-life-cycle`.
- Preserve existing `docs/SDLC.md` Phase 6 branch, release, `tuicr`, and Renovate semantics while splitting multi-thousand-character lines into nested list items and preserving the Phase 7 table and diagram.

## Rejected alternatives
- Move the canonical text into `devops-pr-ci/SKILL.md`: would tie shared human/agent rules to three skill copies.
- Keep cancelled Copilot gate text alongside a disclaimer in `docs/SDLC.md`: violates the single-rule-one-document principle.
