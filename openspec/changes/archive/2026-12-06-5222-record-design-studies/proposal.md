# Proposal: #5222

## Why

Design studies write local files under `.data/`, which git ignores, and leave no machine-readable marker on the issues they inform (#5222). As a result, the project review (#5219) cannot count design studies or join them to issues from a listing snapshot.

## What Changes

- Extend `src/devops_cli/roadmap/signal_link.py` (using its shared CommonMark block extraction and formatter pattern) with `StudyLine`, `StudyLineError`, `format_study_link`, and `parse_study_links` for `<!-- devops-study: {"v":1,"date":"YYYY-MM-DD","topic":"...","decision":"..."} -->`.
- Add `study_lines(snapshot: ListingSnapshot)` in `src/devops_cli/roadmap/project_review/readers.py` to extract study lines from recorded listing snapshots with zero GitHub requests.
- Document the `devops-study` marker, its four fields, and the agent writer rule in `docs/SELF_IMPROVEMENT.md` and across all three copies of `devops-roadmap/SKILL.md` (`.agents/skills`, `.claude/skills`, `.kilocode/skills`).
- Add tests in `tests/roadmap/test_study_line.py`, `tests/roadmap/project_review/test_review_readers.py`, `tests/invariants/test_self_improvement_study_line.py`, and `tests/invariants/test_skills.py`.

## Capabilities

- `roadmap-study-lines`

## Impact

- Code: `src/devops_cli/roadmap/signal_link.py`, `src/devops_cli/roadmap/project_review/readers.py`
- Docs & Skills: `docs/SELF_IMPROVEMENT.md`, `.agents/skills/devops-roadmap/SKILL.md`, `.claude/skills/devops-roadmap/SKILL.md`, `.kilocode/skills/devops-roadmap/SKILL.md`
- Tests: `tests/roadmap/test_study_line.py`, `tests/roadmap/project_review/test_review_readers.py`, `tests/invariants/test_self_improvement_study_line.py`, `tests/invariants/test_skills.py`

## Existing Tool Considered

Uses the repository's existing `markdown-it-py` parser in `src/devops_cli/roadmap/signal_link.py` and `json.loads` (`alternatives.verdict: in-use` in #5222; ~0.3 M tokens and ~1 hour to build the closed schema, snapshot reader, and doc/skill rules).
