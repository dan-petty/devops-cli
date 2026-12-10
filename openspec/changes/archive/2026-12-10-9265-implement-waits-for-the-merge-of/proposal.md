# Proposal: implement waits for the merge of a plan that names a workflow file

## Why
Issue #9265. An implement Job stops at the push step when its agent changes a workflow file that the plan names while the plan is not merged. `merged_workflows` (`roadmap/phases/publish.py`) reads `tasks.md` only on the default branch, so it gives `()` while the plan is only on its branch, and `_refusals` refuses each workflow file. The refusal text matches no rule of `classify_failure` (`roadmap/failure.py`), so the stop gets `ci_infra`, the action left `retry` and `infra=true`. A retry fails the same way until a person merges the plan. In the 7 d to 2026-12-09T21:05Z, 5 runs stopped this way and used 3,908 s and 17.85M tokens.

## What Changes
- `workflow_paths` (`roadmap/phases/publish.py`) is a pure function that gives the workflow files that a `tasks.md` text names. `plan_workflows` reads the `tasks.md` of the plan of an item at a ref of GitHub and uses it. `plan_workflows` replaces `merged_workflows`: `publish` still reads it only on the default branch, so only a merged plan gives `workflows: write`.
- The implement judge (`_plan_reason`, `roadmap/implement/implement.py`) leaves out an item whose plan is not on the default branch and whose `tasks.md` on the plan branch names a workflow file. The reason says that the plan must merge first. The text of the plan branch can only delay a run, so it gives no permission.
- `DueSubject` gets the fact `plan_names_workflow`. When it is true, `due_jobs` sends a Staged item to the G1 path whatever its effort, so `due_jobs` names no `implement` for it. The watch row reads the fact from `tasks.md` at the head of the plan pull request, and marks the green plan ready for a person to merge.
- `classify_failure` gives the class `plan_defect` (action `amend`, `infra=false`) to the refusal "is a workflow file that the plan does not name". After the gate, this refusal means that a merged plan does not name a workflow file that the change needs.
- `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/implement.md` say that a plan that names a workflow file waits for G1 inside the effort pass too. The routing of the Service and the class of a stop are observable, so the change has deltas.

## Capabilities
- Modified: `roadmap-implement-job/selection`, `roadmap-due-jobs`, `roadmap-watch-row`, `roadmap-failure-taxonomy` (ADDED requirements).

## Impact
An item whose open plan names a workflow file no longer starts an agent run before the merge. Inside the effort pass, its plan pull request now goes to G1, and a person merges it, as for an item outside the effort pass. The watch row reads two files of GitHub in each round for each green plan draft that implement would own. A read of a head that the session read before sends `If-None-Match`, so GitHub answers 304 for it. A refused workflow file of a merged plan stops as `plan_defect`.

## Acceptance criteria
The acceptance criteria of #9265, word for word:

- A test in `tests/roadmap/implement/test_roadmap_implement_selection.py` (or next to it): an item in Ready, with an open plan pull request, no plan on the default branch, and a `tasks.md` on the plan branch that names `.github/workflows/example.yml`, is not taken. The reason says that the plan must merge first. An item whose open plan names no workflow file is still taken on the plan branch.
- A test: after the plan merges, implement gives `.github/workflows/example.yml` to `PublishTarget.workflow_paths`, asks for the `workflows` permission, and `publish` accepts a patch that changes the file. A plan that is only on its branch still gives `()` to `PublishTarget.workflow_paths`.
- A test in `tests/roadmap/test_roadmap_failure.py`: the stop text of #7654 above gives the class `plan_defect`. Its action left is not `retry`, and the class is not in the infra classes.
- Live check 1, 7 d after the release is live on the Service and the runner image: for each repository of `service.repos`, this command prints 0. `<since>` is the time of the rollout. For the window of this issue (`since=2026-12-02T21:05:00Z`), it printed 2 for dan-petty/devops-cli.

  ```bash
  uv run devops gh api "repos/<owner>/<repo>/issues/comments?since=<since>&per_page=100" --paginate \
    --jq '[.[] | select(.body | contains("<!-- devops roadmap implement -->")) | select(.body | contains("workflow file that the plan does not name")) | select(.body | contains("Failure class: `ci_infra`"))] | length' \
    | awk '{s += $1} END {print s + 0}'
  ```

- Live check 2, same window: the same command without the `ci_infra` filter prints 0. If it prints more, each of those comments says ``Failure class: `plan_defect` ``, and the plan of its item was on the default branch when its Job started.

## Feasibility
- Read at origin/main 69f7238d3: `implement_phases.py` gives `state.default` to `merged_workflows`; `_refusals` raises `PublishRefusedError` for a workflow file that the list does not name; `_error_stop` sets a class only for `SecurityError`; `_PLAN` of `failure.py` matches only unticked tasks and open findings.
- The repro of the issue on this commit prints `ci_infra retry`.
- Owner decision D3 (#5505): inside the effort pass, `due_jobs` names `implement` for a Staged item, and the watch row sends no ready request (`_plan_owned_by_implement`). So a gate in the judge alone leaves the item with no run and no ready request. The `due_jobs` fact closes this gap.
- ADR 0030 (line 46) and ADR 0059 (line 25) allow `workflows: write` only for a file that the merged plan names, so the plan branch cannot give the permission.

## Existing Tool Considered
No open tool covers this routing: it is the selection and routing logic of the project (the alternatives check of #4078 found none). The change deletes the inline filter of `merged_workflows` for the shared `workflow_paths`. The written cost to build: about 50,000 tokens and 3 hours.

This change fits one pull request.
