# Proposal: #2594

## Why
Issue #2594 notes that `devops review` reads the target project's general conventions (`AGENTS.md` and its peers) into `nearest_conventions`, copies them in `devops review corpus generate` and `_materialize_pr_head`, and defines `ReviewProfiler.set_conventions` and `ReviewProfile.conventions_digest`, yet no prompt builder passes them to a model. Every real review records an empty `conventions_digest`, while `src/devops_cli/ai/tasks/review.md` and `docs/SELF_IMPROVEMENT.md` claim that reviews carry and judge against target conventions. Per ADR 0005 and `docs/SELF_IMPROVEMENT.md`, tools originate review findings and no review stage passes project rules to a model, so the dead conventions plumbing and claims must be removed.

## What Changes
- Remove `conventions_digest` from `ReviewProfile`, remove `set_conventions` and `self._conventions` from `ReviewProfiler`, and remove `"conventions_digest"` from `_score_setup` in `src/devops_cli/commands/review.py`.
- Remove `nearest_conventions`, `_TARGET_CONVENTIONS_CANDIDATES`, `_nearest`, `_read_candidate_conventions_file`, `_is_corpus_root`, `_disk_reader`, `_file_reader`, and `_FileReader` from `src/devops_cli/ai/review/review_environment.py`, and remove `_nearest_conventions` from `src/devops_cli/ai/review/runner.py`.
- Update `_materialize_pr_head` in `src/devops_cli/ai/review/runner.py` so a pull request checkout writes only the head version of changed files and copies no conventions files from the base.
- Remove `CORPUS_CONVENTIONS_FILE` and the `conventions` parameter/write from `generate_corpus` in `src/devops_cli/ai/review/defects.py` and `corpus_generate` in `src/devops_cli/commands/review.py`.
- Update `src/devops_cli/ai/tasks/review.md` so it does not tell the model to judge against target conventions files (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`) that the review never passes.
- Update `docs/SELF_IMPROVEMENT.md` to remove `conventions_digest` and the per-arm conventions swap text.
- Update affected tests in `tests/ai/review/test_review_profile.py`, `tests/ai/review/test_review_project_conventions.py`, `tests/ai/test_review_defects.py`, `tests/commands/test_review_scope.py`, and `tests/ai/client/test_batch_2_review_defects.py`.

## Capabilities
- `ai-review-profile`: remove `conventions_digest` and `set_conventions` while keeping old `profile.json` files readable.
- `review-conventions`: remove `nearest_conventions`, corpus conventions copying, PR base conventions copying, prompt claims, and stale documentation.
- `pr-squash-diff`: remove base conventions reading from the PR review requirement.

## Impact
- Fits in one pull request.
- Removes dead code and misleading documentation across `src/devops_cli/ai/review/`, `src/devops_cli/commands/review.py`, `src/devops_cli/ai/tasks/review.md`, `docs/SELF_IMPROVEMENT.md`, and five test files.
- Existing `profile.json` files on disk that still hold `conventions_digest` continue to load via Pydantic's default extra-ignore behavior.

## Feasibility
Confirmed against the current codebase on `origin/main`:
- `ReviewProfiler.set_conventions` (`src/devops_cli/ai/review/profile.py:321`) has zero callers under `src/`, only `tests/ai/review/test_review_profile.py:380`.
- `nearest_conventions` (`src/devops_cli/ai/review/review_environment.py:139`) is called only by `corpus_generate` (`src/devops_cli/commands/review.py:2001` via `_nearest_conventions`), and `_materialize_pr_head` (`src/devops_cli/ai/review/runner.py:1036`) copies `_TARGET_CONVENTIONS_CANDIDATES`, while no prompt builder reads either copy.
- `src/devops_cli/ai/tasks/review.md:7` still instructs judging against `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`, and `docs/SELF_IMPROVEMENT.md:751,844,896` still documents `conventions_digest` and conventions swaps.

## Existing Tool Considered
No open tool applies to deleting dead project-specific code and updating project prompts and documentation. Deleting by hand removes roughly 150 lines across `src/devops_cli/ai/review/profile.py`, `src/devops_cli/ai/review/review_environment.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/ai/review/defects.py`, `src/devops_cli/commands/review.py`, `src/devops_cli/ai/tasks/review.md`, and `docs/SELF_IMPROVEMENT.md`.
