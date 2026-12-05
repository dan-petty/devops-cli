# Proposal: #5504

## Why

Each roadmap row currently owns its own due check and writes due stamps such as `stage_due` in `src/devops_cli/roadmap/run.py`. Marks can expire, get lost, or disagree with the issue record. ADR 0049 and tracker `#5482` require one pure function (`due_jobs`) as the single source of what work is due for an item.

## What Changes

- Add `src/devops_cli/roadmap/due.py` exporting `Job`, `DueSubject`, and pure `due_jobs(subject) -> frozenset[Job]`, using `phase` (`src/devops_cli/roadmap/phase.py`), `has_person_cause`, outside body hashes (`body_hash.py`), and `due_steps` (`src/devops_cli/roadmap/steps/watch.py`).
- Enforce all skip conditions (`owner/agent`, `owner/human`, `needs-split`, person cause, or running unit), one Staged path (never both), and outside-body hashing for research/premise keys so a refine write makes neither due.
- Include `due_jobs` on `Explanation` and render it in `devops roadmap explain <number>` (`src/devops_cli/roadmap/explain.py`).
- Add the pipeline table to `docs/ROADMAP_WORKFLOW.md` covering every row of `docs/roadmap/jobs.md` with its due predicate, result line, intended result, permission row, mode setting, and tracking issue.

## Capabilities

### New Capabilities

- `roadmap-due-jobs`: Single pure `due_jobs(subject)` evaluator for roadmap item workflows, surfaced in `devops roadmap explain` and documented in `docs/ROADMAP_WORKFLOW.md`.

## Impact

- Pure additive module (`due.py`), minor addition to `Explanation` / `explain.py`, and workflow table documentation. Existing row schedules continue until their adoption issues (`#5024`, `#4574`) switch over.

## Feasibility

Verified on `origin/main`:
- Dependencies `#5495` (`src/devops_cli/roadmap/phase.py`) and `#5502` (`docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md`) are closed and present on `origin/main`.
- `text_of_a_person` / `hash_text` in `src/devops_cli/roadmap/body_hash.py` already compute outside hashes excluding refine and alternatives blocks.
- `due_steps` in `src/devops_cli/roadmap/steps/watch.py` and `ROW_TOKEN_PERMISSIONS` in `src/devops_cli/github/app_installation.py` already exist.

## Existing Tool Considered

Considered `hypothesis==6.170.28` (already locked in the repository) for the state-transition property test harness. No external library encodes devops-cli's GitHub label, job-record, PR, and cluster-unit predicates; cost to build is ~0.3-0.5M tokens and ~1 day.
