# Proposal

## Why

Alert issues filed by the incident step start with `type/bug` and a priority label, so intake adds no effort label (#11289). The stage job plans the item, but the implement job filters on `effort/low` or `effort/medium` and never takes an item with no effort label. In the read-only snapshot of 2026-12-24, `#10926` is open, Planned and without an effort label, and 33 open alert-title bug items have no effort label. `#11012` (closed) shows the same class after an effort label was added.

## What Changes

- The filter-based implement selection repairs the effort of each open Planned item that holds `type/bug`, holds no `effort/*` label, and has an active change folder on the default branch. It derives `Low`, `Medium` or `High` from the merged change design, writes the `effort/*` label through the roadmap store, and then applies the normal filter and effort passes in the same run.
- The derivation is one structured model call with a new Markdown prompt, `src/devops_cli/ai/tasks/roadmap_implement_effort.md`. The user message carries the title and the text of `proposal.md`, `design.md` and `tasks.md` of the active change folder at `origin/<default branch>`. The model returns `low`, `medium` or `high` and a reason. The selection uses the existing `ai.tasks.implement` model task.
- An item that already holds an `effort/*` label keeps it. Selection makes no derivation call and writes no label for it.
- The repair runs for every matching planned bug item in one run, not only for the item that the filter would otherwise take. Existing planned alert items therefore get an effort with no manual command. The repair runs after the round's Status sweep, so an item that the sweep just set to Planned is included.
- The repair is part of `plan_implement` behind `repair_effort=True`. Only the Service implement round passes `True`. `--plan`, `--dry-run`, `devops roadmap explain`, and `--item` keep `False`, write no label and make no model call.
- The values of `roadmap.implement.effort`, the default filter, and the rule that leaves `effort/high` out of the default set do not change.
- Code deleted: none. The change adds one module, one prompt, and one call path in the Service round. It changes no manifest, no cluster resource and no dependency.

The change alters behavior of the Service and its label writes, so it carries a spec delta for `roadmap-implement-job/selection`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/selection`: adds the repair of a missing effort label before the effort filter, the design-based derivation, the preservation of an existing effort, the repair of all matching planned bug items in one run, the path from a refined alert item to selection, and the unchanged effort filter and setting.

## Impact

- `src/devops_cli/roadmap/implement/implement_effort.py` (new): candidate selection, design read, structured call, prompt payload, label write and per-item failure handling.
- `src/devops_cli/ai/tasks/roadmap_implement_effort.md` (new): the model prompt and effort rubric.
- `src/devops_cli/roadmap/implement/implement.py`: `repair_effort` argument of `plan_implement`, the call to the repair before the effort passes, and the module docstring.
- `src/devops_cli/roadmap/implement/implement_submit.py`: `run_implement_round` passes `repair_effort=True` to its selection.
- `tests/roadmap/implement/test_roadmap_implement_selection.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py` and `tests/support/roadmap_implement.py`: the new selection tests, the design parameter of the change-folder builder, and any submit fixture that a planned bug item without effort reaches.
- Documents: `docs/roadmap/implement.md` and `docs/CLUSTER.md`.
- Cost: one structured model call for each planned bug item without an effort label (one item in the snapshot), and one store write for its label. A run with no such item builds no model client and reads no change folder for this repair.

## Feasibility

**Premise verdict:** holds

The premise holds in the tree at `origin/main` commit `f64ce40c1` (`git --version` 2.55.0, `openspec --version` 2.4.2):

- `git grep -n "ItemField.EFFORT" src/devops_cli/roadmap/` prints 3 lines: the field mapping at `src/devops_cli/roadmap/stores/store.py:113`, the intake proposal field at `src/devops_cli/roadmap/intake/intake.py:1455`, and the split write at `src/devops_cli/roadmap/split/split.py:511`. Only intake and split write the field.
- `git grep -n "effort" src/devops_cli/roadmap/implement/implement.py` shows only the filter, effort passes and report. No line writes `ItemField.EFFORT`.
- Intake adds only fields that an issue lacks (`_fields`, `src/devops_cli/roadmap/intake/intake.py:1450`). An alert issue starts with `type/bug`, `scope/monitoring`, `status/new` and a priority label (`_INCIDENT_LABELS` and `_WARNING_TICKET_LABELS`, `src/devops_cli/roadmap/incident.py:95` and `:101`). Therefore intake adds no effort label.
- The default filter includes `status=ready` and `status=planned`, and `effort_filter` and `effort_passes` add `effort/low` and `effort/medium` (`src/devops_cli/roadmap/implement/implement.py:151` and `:159`). `StageFilter.mismatch` reports the missing family for `--why` (`src/devops_cli/roadmap/stage/stage.py:238`).
- `git grep -n "plan_implement(" src/devops_cli/` prints the definition (`implement.py:663`), the Service round (`implement_submit.py:1053`), the re-judge before a create (`implement_submit.py:919`), the CLI plan and prepare paths (`commands/roadmap_jobs.py:1237`, `:1301`) and `explain` (`src/devops_cli/roadmap/explain.py:191`, `:282`). The Service round already reads the plans once (`implement_submit.py:1030`) and runs the Status sweep before its selection (`:1033`).
- `store.set_field` changes a field's label family and job record in one write (`src/devops_cli/roadmap/stores/store.py:1745`), and the GitHub store keeps the written issue in its listing cache (`src/devops_cli/roadmap/stores/github_store.py:2339`). So a write made before `named_items` changes the label that the filter sees in the same run.
- The change folder of an issue is read at a revision with `tree_files` and `files_at` (`src/devops_cli/roadmap/plan_read.py:95` and `:101`). The existing structured call is `chat_structured` (`src/devops_cli/ai/client/structured.py:428`), used by `GatewayReviewJudge` with `ai.for_task` and `get_ai_api_key` (`src/devops_cli/roadmap/steps/review_judge.py:91` and `:105`). The Service pod holds `DEVOPS_CLI_AI_API_KEY` (`k8s/devops/roadmap-service/deployment.yaml:115`), and the `implement` AI task exists in `AITasksConfig` (`src/devops_cli/config/settings.py:1051`).
- A probe over the read-only snapshot `/run/roadmap/work/github/issue-index.jsonl` on 2026-12-24 counts 33 open bug issues whose title names an alert and that hold no `effort/*` label: 29 `status/new`, 2 `status/blocked`, 1 `status/ready` and 1 `status/planned` (`#10926`). The snapshot records `#11012` (closed) with `effort/medium`.

## Existing Tool Considered

No open tool or library assigns an effort label from an issue design. The alternatives check recorded on 2026-12-24 in the issue body names no tool, and the two searches that it lists found only GitHub label documentation. The need is internal, and the project already has the structured model client, the store write and the change-folder reader. Written cost to build, keep and fix the internal path until it matches a tool: about 15k-25k tokens to build, 5k-10k tokens a year to keep and fix, and 1-2 days elapsed. The change builds one small module, one prompt and one call in the Service round.

Internal code deleted: none.
