# Proposal

## Why

Open issue #11403 reports that `devops roadmap split` files each part of a stalled item without a `type/*` label. `_file_part` builds its `IntakeDecision` with the Status, Priority, Value and Effort fields and no `labels`, and the part then holds a Priority, so intake never decides it again and no later job adds the label. A `task(...)` part is therefore no task for the task row, and a `fix(...)` part misses the `type=bug` filters of the stage and implement rows.

## What Changes

- `_file_part` in `src/devops_cli/roadmap/split/split.py` resolves the `type/*` label of the part title through `requested_labels` in `src/devops_cli/roadmap/title_labels.py` and passes it in `IntakeDecision.labels`, so the issue that intake creates holds the label.
- A part titled `fix(...)` holds `type/bug`, and a part titled `task(...)` holds `type/task`, which makes `Item.is_task` true for the task part.
- Tests in `tests/roadmap/split/test_roadmap_split.py` prove both labels and the task recognition.
- This changes an observable label of every filed split part, so the change carries a spec delta for `roadmap-split`.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-split`: Adds a requirement that a split part filed through intake holds the `type/*` label that its title type maps to.

## Impact

- Code: `src/devops_cli/roadmap/split/split.py`
- Tests: `tests/roadmap/split/test_roadmap_split.py`
- Spec: `openspec/specs/roadmap-split/spec.md` after archive
- Dependencies, commands, options, messages and generated documents: none.

## Feasibility

**Premise verdict:** holds

The repository confirms each statement of open issue #11403 on 2026-12-25:

- `_file_part` at `src/devops_cli/roadmap/split/split.py:502-513` builds `IntakeDecision` with `fields` for Status, Priority, Value and Effort and no `labels`.
- Intake files a new candidate with `decision.labels` and the field labels in one `create_issue` request at `src/devops_cli/roadmap/intake/intake.py:1897-1907`, but the split decision has no labels to add.
- `Item.is_task` reads the label `type/task` at `src/devops_cli/roadmap/stores/store.py:799-803`.
- `CONST_ROADMAP_COMMIT_TYPE_LABELS` at `src/devops_cli/config/constants.py:4919-4932` maps `fix` to `type/bug` and `task` to `type/task`.
- The split prompt asks for `task(<scope>):` titles at `src/devops_cli/ai/tasks/roadmap_split.md:9`, and the cluster ConfigMap sets `roadmap.split.mode` to `"on"` at `k8s/devops/configmap.yaml:345-346`.
- `uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py` passed 19 tests on the base tree.
- `uv run python -c "from devops_cli.config.constants import CONST_ROADMAP_COMMIT_TYPE_LABELS as M; from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS as W; declared={s.name for s in W}; print('all type labels declared:', set(M.values()) <= declared)"` printed `all type labels declared: True`, so every type label of the mapping is a workflow label that the package declares.

## Existing Tool Considered

The alternatives check recorded in open issue #11403 found no open tool or library that covers this need (`Tool: none found`). The change builds on the project's own label resolver in `src/devops_cli/roadmap/title_labels.py` and adds about 6 lines of source code and about 40 lines of test code. The estimated cost to write, keep and fix this code until it matches an outside tool is about 1,500 tokens and under 0.5 hours, and no outside tool handles the in-process split filing path. Internal code deleted: none.
