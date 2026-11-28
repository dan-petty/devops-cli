# Design

## Decisions
- Remove the dead conventions plumbing (`conventions_digest`, `set_conventions`, `nearest_conventions`, `_TARGET_CONVENTIONS_CANDIDATES`, `CORPUS_CONVENTIONS_FILE`, and base conventions copying in `_materialize_pr_head`) rather than wiring `AGENTS.md` into `group_analysis`. Per ADR 0005 (`docs/adr/0005-review-findings-come-from-tools-not-models.md:14-35`), static tools originate findings and project rules live in `.devops/review.toml` rather than target prose passed to models.
- Keep `reviewed_tree` and `validate_criteria_command` (plus `_repo_root`) in `src/devops_cli/ai/review/review_environment.py`, because `src/devops_cli/ai/review/pipeline.py:48` and `src/devops_cli/ai/review_schema.py:418` use them.
- Keep the two single-branch base-resolution tests in `tests/ai/review/test_review_project_conventions.py:318-358` (`prepare_branch_content` against `origin/main` and missing base) without `nearest_conventions`, and update the module's remaining tests to verify that `review_environment` exposes neither `nearest_conventions` nor `_TARGET_CONVENTIONS_CANDIDATES`.
- Preserve `ReviewProfile.load` compatibility for old `profile.json` files containing `conventions_digest` via Pydantic's default `extra="ignore"` without adding a shim field.

## Rejected alternatives
- **Pass `nearest_conventions` into the `group_analysis` prompt and call `set_conventions`**: Rejected because ADR 0005 (`docs/adr/0005-review-findings-come-from-tools-not-models.md:14-35`) establishes that tools originate findings and models only explain tool findings; injecting `AGENTS.md` into review prompts would reintroduce target prose rules into model prompts.
- **Keep `conventions_digest` as an unused field on `ReviewProfile`**: Rejected because `AGENTS.md` and `openspec/config.yaml` prohibit legacy shims and dead fields in pre-1.0 software, and Pydantic ignores extra keys on `ReviewProfile.load` (`src/devops_cli/ai/review/profile.py:185`) without needing the field.
- **Delete `tests/ai/review/test_review_project_conventions.py` outright**: Rejected because `tests/ai/review/test_review_project_conventions.py:318-358` holds the only `prepare_branch_content` coverage for single-branch clones with `origin/main` and with no base branch.
