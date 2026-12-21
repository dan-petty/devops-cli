# Tasks

## 1. The lock-name helper uses the item shard

Kind: behavior. Reads: `src/devops_cli/github/repo_ref.py`, `tests/github/test_repo_ref.py`, `docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md`. Changes: `tests/github/test_repo_ref.py`, `src/devops_cli/github/repo_ref.py`.

- [ ] 1.1 In `tests/github/test_repo_ref.py:211-216`, change the expected refine lock name from `refine-example-owner.devops-cli-42` to `refine-example-owner.devops-cli-shard-10`, and add `test_a_lock_name_uses_the_item_shard`: item 42 gives `refine-example-owner.devops-cli-shard-10`, item 58 gives the same name, item 43 gives another name, and `item=None` gives no `-shard-` suffix. On the base, the changed expectation and the new test fail.
  - Verification: `$ uv run pytest -n 4 tests/github/test_repo_ref.py` (fails before 1.2 and passes after)
- [ ] 1.2 In `src/devops_cli/github/repo_ref.py:198-203`, change `RepoRef.lock_name` to append `-shard-<item % 16>` for a row with an item and no suffix for `item is None`, with a module constant of 16 and a docstring that names the sharded Argo mutex and ConfigMap key form and the 16 shards.
  - Verification: `$ uv run pytest -n 4 tests/github/test_repo_ref.py`
  - Verification: `$ uv run mypy src/devops_cli/github/repo_ref.py`

## 2. The five per-item WorkflowTemplates use sharded mutex names

Kind: manifests. Reads: `k8s/devops/workflowtemplate-devops-cli-noop.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/workflowtemplate-roadmap-refine.yaml`, `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`, `tests/k8s/test_k8s_cluster_job.py`, `tests/k8s/test_roadmap_refine_template.py`. Changes: those five WorkflowTemplates, `tests/k8s/test_k8s_cluster_job.py`, `tests/k8s/test_roadmap_refine_template.py`.

- [ ] 2.1 Replace the mutex name in the five templates: `workflowtemplate-devops-cli-noop.yaml:26` with `item-{{workflow.parameters.repo}}-shard-{{=asInt(workflow.parameters.item) % 16}}`; `workflowtemplate-roadmap-implement.yaml:45` and `workflowtemplate-stage.yaml:69` with `item-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`; `workflowtemplate-roadmap-refine.yaml:42` with `refine-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`; and `workflowtemplate-roadmap-alternatives.yaml:44` with `alternatives-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`. Update the comments in `workflowtemplate-devops-cli-noop.yaml:18`, `workflowtemplate-roadmap-implement.yaml:12` and `workflowtemplate-stage.yaml:25` to name `-shard-<k>` with `<k>` the item number modulo 16. Leave `intake-{{workflow.parameters.repo}}` and `task-{{workflow.parameters.repo}}` unchanged.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [ ] 2.2 Update the existing mutex assertions in `tests/k8s/test_k8s_cluster_job.py:484-486` and `tests/k8s/test_roadmap_refine_template.py:52` to the new sharded expressions, and update any other test that asserts an old per-item mutex name.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py tests/k8s/test_roadmap_refine_template.py`
- [ ] 2.3 Confirm that no WorkflowTemplate still puts `workflow.parameters.item` into a mutex name.
  - Verification: `$ ! git grep -nE '(item|refine|alternatives)-\{\{workflow\.parameters\.(lock|repo)\}\}-\{\{workflow\.parameters\.item\}\}' -- k8s/devops/`
- [ ] 2.4 Validate the rendered base with kubeconform and kube-linter.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 3. The documents state the sharded lock names

Kind: documents. Reads: `docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md`, `docs/CLUSTER.md`, `k8s/README.md`. Changes: those three documents.

- [ ] 3.1 Amend section 4 of `docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md` to `<row>-<owner>.<name>[-shard-<k>]`, where `<k>` is the item number modulo 16 for a row with an item and the suffix is absent for a per-repository row. Add a Status History line dated 2026-12-21 that records the amendment for #10868.
  - Verification: `$ uv run devops docs check`
- [ ] 3.2 Update the mutex description in `docs/CLUSTER.md:93` and `docs/CLUSTER.md:106` to `item-<owner>.<name>-shard-<k>` with 16 shards, and update the no-op description in `k8s/README.md:85` to the sharded mutex form.
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [ ] 4.1 Run the targeted tests, the manifest hooks, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/github/test_repo_ref.py tests/k8s/test_k8s_cluster_job.py tests/k8s/test_roadmap_refine_template.py`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10868-per-item-mutex-names-grow-argo --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10868-per-item-mutex-names-grow-argo` after every task is ticked and the checks pass.
- Pending an agent: between 7 and 14 days after the release, run `kubectl get workflowtemplate -n devops -o yaml`, `uv run devops prometheus query 'max_over_time(container_memory_working_set_bytes{container="controller",namespace="argo-workflows"}[7d])'` and `uv run devops prometheus query 'count(argo_workflows_locks_taken_total)'`, and post in one comment on #10858 the five template mutex names, the working-set values and the lock-name counts: each mutex name uses the sharded expression, the lock-name labels are shards 0 to 15 with no item number, and the working set stays flat while the lock-name count does not grow with each item.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
