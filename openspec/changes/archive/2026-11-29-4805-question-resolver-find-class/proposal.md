# Proposal: #4805

## Why
Open New items wait on a person for days when no job finds open questions, extracts their causes, and classifies which questions can be answered from project records versus those reserved for the owner or post-merge steps (#4805).

## What Changes
- Add `ResolveRecordKey` (`resolve.input_hash`, `resolve.answers`, `resolve.owner_asked`, `resolve.commented_at`, `resolve.failed_reason`) to `src/devops_cli/roadmap/stores/store.py`.
- Add `CONST_ROADMAP_RESOLVE_COMMENT_MARKER` (`<!-- devops roadmap resolve -->`) to `CONST_ROADMAP_JOB_COMMENT_MARKERS` in `src/devops_cli/config/constants.py` and `("<!-- devops roadmap resolve -->", "resolve")` to `COMMENT_JOBS` in `src/devops_cli/roadmap/stores/comment_repeat.py`.
- Add `src/devops_cli/roadmap/resolve.py` with candidate selection/filtering/ordering, deterministic question extraction from five sources, the five-stage rule chain (`FORM`, `WAIT` with `wake_at`, `P_STEP`, `OWNER`, `ANSWERABLE`), `OWNER_ONLY_CLASSES`, the owner-decision index (`docs/adr/0038-owner-decisions-on-what-agents-may-do.md` first plus dated owner-decision comments without job markers), and resumable single-write state persistence.
- Add `devops roadmap resolve` (`--item`, `--limit`, `--plan`, `--dry-run`) in `src/devops_cli/commands/roadmap_jobs.py` and `src/devops_cli/commands/roadmap.py`, plus request-plan support and help/messages entries.
- Regenerate CLI reference docs and update `docs/TELEMETRY.md` / `src/devops_cli/telemetry/instruments.py` repeat-counter series count if needed.

## Capabilities

### New Capabilities
- `roadmap-resolve`: selects items with open questions from `service.repos`, extracts questions deterministically, classifies them through `FORM`, `WAIT`, `P_STEP`, `OWNER`, `ANSWERABLE`, indexes owner decisions without treating `OWNER` association alone as a source, and exposes `devops roadmap resolve`.

## Impact
- `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/comment_repeat.py`, `src/devops_cli/roadmap/stores/store.py`
- `src/devops_cli/roadmap/resolve.py`, `src/devops_cli/roadmap/request_plan.py`
- `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/commands/roadmap.py`
- `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, regenerated `docs/`
- New tests in `tests/roadmap/test_roadmap_resolve.py`

## Feasibility
Confirmed against `src/devops_cli/roadmap/stores/store.py` (`JobRecord`, `_JOB_RECORD_KEYS`), `src/devops_cli/roadmap/stores/comment_repeat.py:53` (`COMMENT_JOBS`), `src/devops_cli/github/repo_ref.py:67` (`ServiceRow.RESOLVE`), `docs/adr/0038-owner-decisions-on-what-agents-may-do.md`, and `src/devops_cli/roadmap/refine/refine.py`. Fits in one pull request. Schedule/CronWorkflow manifests (#4809), two-container template (#7280), and the 113-question census fixture (#7281) stay out of this change.

## Existing Tool Considered
`github/gh-aw` (MIT, maintained) covers generic workflow triage, not deterministic `### Key questions`/`stage.pending` extraction, the ADR 0020 five-class rule chain, the ADR 0038 owner-decision index, or `ResolveRecordKey` persistence. Reuses `markdown-it-py` (via existing `commonmark_parser`), `trust.py`, and `comment_repeat.py`; builds the resolver (~300 lines, ~120k tokens, ~4 hours). Deletes no existing module.
