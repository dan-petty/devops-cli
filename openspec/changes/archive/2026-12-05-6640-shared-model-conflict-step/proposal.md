## Why
#6703 and #6790 already moved `fix-conflict` onto the `prepare`, `agent`, and `publish` phases and removed its own network git code (`OriginGit`), leaving only the shared model conflict step of #6640 unbuilt (`src/devops_cli/roadmap/phases/rebase.py`, `src/devops_cli/roadmap/steps/fix_conflict_phases.py`, `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`).

## What Changes
- Add a shared model conflict resolver in `src/devops_cli/roadmap/phases/rebase.py` (`resolve_stop_with_model`) with prompt `src/devops_cli/ai/tasks/roadmap_resolve_conflict.md`.
- Run deterministic rules first at each rebase stop (`--ours` / `git rm` for generated docs and `uv.lock`, plus `uv lock`), and pass only remaining non-release conflicts with `base`, `ours`, `theirs`, and change-folder `plan_scope` to the model.
- Wire `fix-conflict`, `implement`, and `fix-checks` agent phases to use the shared step without GitHub credentials in the model environment, stopping with failure class `conflict` and pushing nothing when a conflict remains unsettled.
- This change fits in one pull request.

## Feasibility
Confirmed against `origin/main`:
- `src/devops_cli/roadmap/phases/rebase.py` runs only deterministic `settle_stop` on generated docs and `uv.lock` and returns `None` for any source conflict.
- `src/devops_cli/roadmap/steps/fix_conflict.py` documents `Tier 2 (model) is not built: another conflict stops the round`, while `fix_conflict_phases.py` and `fix_checks_phases.py` already run on `prepare`, `agent`, and `publish`.

## Existing Tool Considered
No open library settles repository conflicts with OpenSpec `plan_scope` and the repository's generated-docs/lockfile rules. The change reuses `pydantic_ai.Agent`, existing phase modules (`roadmap/phases/`), and `plan_read` helpers (~180 lines across existing modules; estimated ~25k tokens to build, ~8k to maintain, and 2 days). Internal duplicated fallback text without a model resolver in `fix_conflict_phases` is replaced by the shared resolver seam.
