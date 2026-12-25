# Design

## Context

See `proposal.md` for the defect and its impact. `_file_part` at `src/devops_cli/roadmap/split/split.py:481-516` builds a frozen `IntakeDecision` and passes it to `apply_intake`. That decision has no `labels`, and `_placement_target` at `src/devops_cli/roadmap/intake/intake.py:1897-1907` creates a new issue with only `decision.filing_labels`, `decision.labels` and the field labels. `decision.filing_labels` stays empty for split parts, so the created issue holds no `type/*` label.

`src/devops_cli/roadmap/title_labels.py` owns the title-to-label rule for intake and pull requests. Its `requested_labels(title)` function at `src/devops_cli/roadmap/title_labels.py:59-67` returns the `type/*` label and the `scope/*` label that `commit_type` and `commit_scope` derive, using `CONST_ROADMAP_COMMIT_TYPE_LABELS`. `title_labels(title, declared)` at `src/devops_cli/roadmap/title_labels.py:70-79` filters those labels against a declared-name collection.

## Goals / Non-Goals

**Goals:**
- Every split part with a typed title is filed with its `type/*` label by the existing title-label resolver.
- A `task(...)` split part holds `type/task`, so `Item.is_task` returns true at `src/devops_cli/roadmap/stores/store.py:799-803`.
- A `fix(...)` split part holds `type/bug`.

**Non-Goals:**
- No scope label (`scope/*`) is added to split parts. The issue asks only for the `type/*` label.
- No change to how split validates part titles, to `run_split` bounds, or to the split prompt.
- A part title with no recognized conventional type still gets no type label.
- The Status does not change. The split files a task part as New, as intake does. The row `task` takes it when its Status is Ready.

## Decisions

### Use `requested_labels` to resolve the part type label

In `_file_part`, compute `type_label = requested_labels(part.title)[0]` and pass `labels=(type_label,) if type_label else ()` to `IntakeDecision`. Importing `requested_labels` from `devops_cli.roadmap.title_labels` reuses the mapping in `CONST_ROADMAP_COMMIT_TYPE_LABELS` and the title parser in `src/devops_cli/roadmap/commit_title.py:35-40`, which recognizes the type `task`.

`requested_labels` needs no declared-label collection. Every value of `CONST_ROADMAP_COMMIT_TYPE_LABELS` is a label of `WORKFLOW_LABELS` in `src/devops_cli/roadmap/workflow_labels.py:60-78`, which the package declares itself. The command `uv run python -c "from devops_cli.config.constants import CONST_ROADMAP_COMMIT_TYPE_LABELS as M; from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS as W; declared={s.name for s in W}; print('all type labels declared:', set(M.values()) <= declared)"` prints `all type labels declared: True`. The declared-label filter of `title_labels` at `src/devops_cli/roadmap/title_labels.py:74-76` therefore cannot remove a type label that `requested_labels` returns.

## Rejected alternatives

- **Duplicate the type mapping in `split.py`** with `CONST_ROADMAP_COMMIT_TYPE_LABELS.get(commit_type(part.title))`: a second mapping duplicates `requested_labels` at `src/devops_cli/roadmap/title_labels.py:59-67` and can drift from the resolver that intake uses at `src/devops_cli/roadmap/intake/intake.py:836`.
- **Read `.github/labels.yml` and call `title_labels(title, declared)`** to add scope labels too: `declared_labels` at `src/devops_cli/roadmap/pull_labels.py:52-55` reads the file through the store and raises when the file is missing or unreadable, and intake treats that as a `ConfigurationError` at `src/devops_cli/roadmap/intake/intake.py:783-800`. Split needs no read for its type label, and scope labels are outside this issue.

## Risks / Trade-offs

- [A part title holds a type that the mapping does not cover] → `requested_labels` returns `None` for the type, so the part is filed without a `type/*` label as before and no error is raised.
- [A future change removes a type label from `WORKFLOW_LABELS`] → `requested_labels` still returns the mapping value; if the declared filter is needed later, add it with a declared-label source instead of duplicating the mapping.

## Migration Plan

No migration. The change affects only newly filed split parts; existing parts keep their labels.
