# Proposal: #4819

## Why
No job splits a stalled item into smaller deliverables. Items with `needs-split`, `stage.needs_split`, `refine.needs_split`, repeated size-cause stage/implement stops, or size-related `FailureLedger` suspensions wait manually while `ci_infra` and non-size failures account for most stops.

## What Changes
- Add `SplitRecordKey` (`split.input_hash`, `split.parts`, `split.filed_at`, `split.declined`) in `src/devops_cli/roadmap/stores/store.py` and `CONST_ROADMAP_SPLIT_COMMENT_MARKER` in `src/devops_cli/config/constants.py` and `COMMENT_JOBS`.
- Add `src/devops_cli/roadmap/split/` (`__init__.py` and `split.py`) implementing stall classification (removing `ci_infra`, provider, `refused_tool`, conflict, open-dependency, and person-wait causes first, and rejecting plans under the 5-path task-group cap with `under_cap`), `SplitPlan` generation with 1 repair, deterministic validation (exact 1-to-1 parent criterion coverage, <= 5 `changes` paths per task group, 2–5 acyclic parts), intake filing + sub-issue linking (`add_sub_issue`), resumable `split.parts` checkpoints, milestone comment-only behavior, parent reason comment, and bounds (2 items/run, 5 parts/item, 10 parts/day, 300,000 tokens/item, 0.05 USD/run).
- Add prompt `src/devops_cli/ai/tasks/roadmap_split.md`.
- Add CLI command `devops roadmap split` (`--plan`, `--confirm`, `--dry-run`, `--item`, `--limit`) in `src/devops_cli/commands/roadmap_jobs.py` and `src/devops_cli/commands/roadmap.py`.
- Register `split` in `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py`) with `ServiceRow.SPLIT`, including its due predicate (`is_split_due`) when an open item holds `needs-split` and no active split unit runs.
- Update `docs/roadmap/jobs.md` to reference `#4819` for `split` and remove the `#4812` line, plus update `docs/TELEMETRY.md` and `docs/roadmap/package-layout.md`.

## Capabilities
- `roadmap-split`

## Impact
- `src/devops_cli/roadmap/split/__init__.py`
- `src/devops_cli/roadmap/split/split.py`
- `src/devops_cli/ai/tasks/roadmap_split.md`
- `src/devops_cli/roadmap/stores/store.py`
- `src/devops_cli/roadmap/stores/comment_repeat.py`
- `src/devops_cli/roadmap/run.py`
- `src/devops_cli/commands/roadmap_jobs.py`
- `src/devops_cli/commands/roadmap.py`
- `src/devops_cli/config/constants.py`
- `src/devops_cli/lang/en/{help,messages}.py`
- `docs/roadmap/jobs.md`, `docs/roadmap/package-layout.md`, `docs/TELEMETRY.md`
- `tests/roadmap/split/test_roadmap_split.py`

## Feasibility
Confirmed against `origin/main`: `ServiceRow.SPLIT` exists in `src/devops_cli/github/repo_ref.py:69` and `ROW_TOKEN_PERMISSIONS`, `NewCandidate` and `add_sub_issue` exist in `intake.py` and `stores/`, `FailureClass`/`FailureLedger` exist in `failure.py`/`run.py`, and `#4793` and `#4566` are closed.

## Existing Tool Considered
`eyaltoledano/claude-task-master` (per 2026-12-02 `partly` alternatives check) expands tasks into subtasks with cost tracking, but lacks GitHub sub-issue intake filing, stall classification, exact criterion coverage verification, resumable records, and run spend caps. Extending the internal codebase costs ~150,000 tokens and ~5 hours to build.
