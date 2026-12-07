# Proposal: #8988

## Why
`post_merge_step_kind` classifies any step with a `devops` command and post-merge timing as `PostMergeStepKind.AGENT` before checking `owner_class_of`. As a result, owner-only steps (`AGENTS.md:21`) such as `devops infra onboard ... --confirm`, `devops gh release create`, or risk acceptances past the 14-day limit become `Pending an agent after the release` instead of `Pending a person after the merge`.

## What Changes
- Move `ALLOWED_OWNER_CLASS_SOURCES`, `OwnerOnlyClass`, `OWNER_ONLY_CLASSES`, `_USER_CONFIG_HOME_DIR`, `_OWNER_PATTERNS`, and `owner_class_of` from `src/devops_cli/roadmap/resolve.py` to `src/devops_cli/roadmap/owner_steps.py` with zero `devops_cli.roadmap` imports, and re-export the public symbols from `resolve.py`.
- Add the `"risk acceptance"` class (`AGENTS.md:21`, quote `accepts a risk past the 14-day limit`) and narrow patterns for release creation/publishing/pushing/merging (`gh release create`), risk acceptance past the 14-day limit, and `devops infra onboard ... --confirm`.
- Update `post_merge_step_kind` in `src/devops_cli/roadmap/post_merge_step.py` to return `PostMergeStepKind.PERSON` when `owner_class_of(question)` or `owner_class_of(answer)` matches, while keeping `None` for pre-build owner questions and `AGENT` for live-proof commands.
- Remove the unused `_is_post_merge_person_question` helper from `src/devops_cli/roadmap/refine/refine.py`.

## Capabilities
- `roadmap-refine/waits`: Owner-only post-merge steps keep `Pending a person after the merge` even when they name a `devops` command.

## Impact
- `src/devops_cli/roadmap/owner_steps.py` (new)
- `src/devops_cli/roadmap/resolve.py`
- `src/devops_cli/roadmap/resolve_answer.py`
- `src/devops_cli/roadmap/post_merge_step.py`
- `src/devops_cli/roadmap/refine/refine.py`
- `tests/roadmap/refine/test_roadmap_refine_person_wait.py`
- `tests/roadmap/test_roadmap_resolve_answer.py`
- `tests/roadmap/test_roadmap_resolve.py`

## Feasibility
Confirmed in `src/devops_cli/roadmap/post_merge_step.py:60-79`, `src/devops_cli/roadmap/resolve.py:87-248,530-535`, and `src/devops_cli/roadmap/refine/refine.py:1943-1945`.

## Existing Tool Considered
No open tool encodes the owner-only step rules of `AGENTS.md:21`. Reusing `owner_class_of` avoids a separate classifier. Cost: ~25k tokens and 1 hour for one pull request.
