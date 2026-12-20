# Tasks

## 1. Refine one item when the rules of a round take it (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/run.py`,
`src/devops_cli/commands/roadmap_jobs.py`. Changes: `src/devops_cli/roadmap/refine/refine.py`,
`src/devops_cli/roadmap/refine/refine_job.py`, `src/devops_cli/commands/roadmap_jobs.py`,
`src/devops_cli/lang/en/help.py`, `tests/roadmap/refine/test_roadmap_refine_job_item.py`.

- [x] 1.1 Add the failing tests to `tests/roadmap/refine/test_roadmap_refine_job_item.py`. They assert that
  `--job-item 42` takes item 42 and not item 43 when the rules take both, that it makes no model call for an item
  that the rules make wait and exits 0, that it excludes `--item`, that a typed stop exits 1 and a Valkey that does
  not answer exits 75, that the token request holds the permissions of `ServiceRow.REFINE`, that a body that changed
  between the read and the write stops the write, and that one `job=refine` result line holds `tokens` and
  `cost_usd_micros`.
  Verification: `$ uv run pytest -n 2 tests/roadmap/refine/test_roadmap_refine_job_item.py`
- [x] 1.2 Move the read of the tree and the selection of `plan_refine` into `select_refine_round`, add the
  argument `job_item` to `_select_round`, `plan_refine` and `select_refine_round`, and add `run_refine_job`
  (`src/devops_cli/roadmap/refine/refine_job.py`), which holds the body of the old row runner. Add `--job-item` to
  `devops roadmap refine` with its help text, a blobless clone when no `--source` is given, the token scope of
  `ServiceRow.REFINE`, the shared request windows and the result lines on stderr.
  Verification: `$ uv run pytest -n 2 tests/roadmap/refine tests/roadmap/test_roadmap_run_checkout.py tests/roadmap/stores/test_github_store_path_changed_at.py`

## 2. Build and submit the unit (behavior)

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/alternatives_submit.py`.
Changes: `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/refine_submit.py`,
`src/devops_cli/roadmap/run.py`, `tests/roadmap/test_roadmap_refine_pod.py`, `tests/support/roadmap_refine.py`,
`tests/roadmap/test_roadmap_run_scoped_update.py`.

- [x] 2.1 Add the failing tests to `tests/roadmap/test_roadmap_refine_pod.py`. They assert that the row creates one
  Workflow for each selected item with no model call, no wait and no owner reference, that two creates for one item
  and one body give one name and the second gets 409, that a body edit gives a new name, that an ended unit is
  deleted before the create and a running unit is not, that nothing is created during the maintenance pause, and
  that the scoped refine of a comment creates one Workflow for its item with no model call.
  Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_refine_pod.py`
- [x] 2.2 Add `refine_workflow`, `refine_job_name`, `refine_job_labels`, `refine_jobs_selector` and
  `refine_workflow_arguments` to `src/devops_cli/k8s/cluster_job.py`, add `run_refine_round` and
  `submit_refine_unit` to `src/devops_cli/roadmap/refine_submit.py`, and make `_run_refine_adapter` and
  `_refine_one` submit. Point the refine tests at `run_refine_job` through `tests/support/roadmap_refine.py`.
  Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_refine_pod.py tests/roadmap/test_roadmap_run_scoped_update.py tests/roadmap/test_roadmap_run_lane_table.py`

## 3. Add the template and the network policy (behavior)

Kind: behavior. Reads: `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`,
`k8s/devops/workflowtemplate-roadmap-intake.yaml`, `k8s/devops/networkpolicy-research.yaml`. Changes:
`k8s/devops/workflowtemplate-roadmap-refine.yaml`, `k8s/devops/networkpolicy-research.yaml`,
`k8s/devops/kustomization.yaml`, `tests/k8s/test_roadmap_refine_template.py`.

- [x] 3.1 Add the failing test `tests/k8s/test_roadmap_refine_template.py`. It asserts the fields of the
  template, the labels, the Secret references, the policy `searxng-refine-clients` and the entry of the
  kustomization.
  Verification: `$ uv run pytest -n 2 tests/k8s/test_roadmap_refine_template.py`
- [x] 3.2 Add the template, the policy and the kustomization entry. Update the header of
  `networkpolicy-research.yaml`.
  Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pytest -n 2 tests/k8s`

## 4. Remove the carrier of the stage due stamp (behavior)

Kind: behavior. Changes: `src/devops_cli/roadmap/run.py`, `src/devops_cli/config/constants.py`,
`tests/roadmap/test_roadmap_run_due_table.py`.

- [x] 4.1 Change `test_stage_runs_before_refine_and_refine_writes_no_stage_due_stamp` so that it builds no
  `JobOutcome(set_ready=True)` and asserts that `schedule.json` holds no `stage_due` entry. Drop the test of a failed
  refine that readied an item. Remove `JobOutcome.set_ready`, `_outcome_of_failure` and
  `CONST_ROADMAP_STAGE_DUE_STAMP`, and the docstrings that name the stamp.
  Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_run_due_table.py tests/roadmap/test_roadmap_run_service.py`

## 5. Update the documents (docs)

Kind: docs. Changes: `docs/CLUSTER.md`, `docs/roadmap/jobs.md`, `docs/roadmap/refine.md`,
`docs/commands/roadmap.md`, `docs/CLI_REFERENCE.md`.

- [x] 5.1 Tell that the refine unit runs in its own pod, that the Service selects and submits, that the row keeps
  its clone for the selection, and which shape the unit has and why (design.md, "One container"). Regenerate the
  command reference.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 6. Check what the change touched

- [x] 6.1 Run the tests that the CI shards run for each area of the change.
  Verification: `$ uv run pytest -n 2 tests/roadmap tests/k8s tests/commands tests/invariants tests/docs tests/test_architectural_invariants.py`

## 7. Archive

- [x] 7.1 Archive the change after the last task, and set the Purpose of each new spec by hand.
  Verification: `$ uv run devops openspec archive 4568-roadmap-refine-pod && uv run openspec validate --all --strict`

## Workflow follow-up

- The three phases `prepare`, `agent` and `publish` for the refine unit wait for #10265 (design.md, "One container").
- The removal of `enqueue_scoped`, `_pending_scoped` and the `urgent_placed` key waits for #4574.

Pending an agent: after the release that holds this change, run `kubectl get workflows.argoproj.io -n devops -l app.kubernetes.io/component=roadmap-refine -o wide` once the first due unit has ended and before `ttlStrategy.secondsAfterSuccess` deletes it, and post in one comment on #4568 the Workflow name and the `job=refine` result line of each unit, which must end Succeeded. Seven days after the release, run the same command and post the count of units that ended Failed or Error because their pod was deleted, which must be 0.

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD), and decide whether the unit may keep one container until #10265 gives it the three phases.
