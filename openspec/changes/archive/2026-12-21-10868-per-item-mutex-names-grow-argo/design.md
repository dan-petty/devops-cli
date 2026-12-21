# Design

## Context

The controller keeps a map entry for each mutex name that it has seen. In this repository, five WorkflowTemplates build the mutex name from `workflow.parameters.item`:

| Template | Current mutex | Line |
| :--- | :--- | :--- |
| `devops-cli-noop` | `item-{{workflow.parameters.repo}}-{{workflow.parameters.item}}` | `k8s/devops/workflowtemplate-devops-cli-noop.yaml:26` |
| `roadmap-implement` | `item-{{workflow.parameters.lock}}-{{workflow.parameters.item}}` | `k8s/devops/workflowtemplate-roadmap-implement.yaml:45` |
| `roadmap-stage` | `item-{{workflow.parameters.lock}}-{{workflow.parameters.item}}` | `k8s/devops/workflowtemplate-stage.yaml:69` |
| `roadmap-refine` | `refine-{{workflow.parameters.lock}}-{{workflow.parameters.item}}` | `k8s/devops/workflowtemplate-roadmap-refine.yaml:42` |
| `roadmap-alternatives` | `alternatives-{{workflow.parameters.lock}}-{{workflow.parameters.item}}` | `k8s/devops/workflowtemplate-roadmap-alternatives.yaml:44` |

The two other dynamic mutexes name only the repository: `intake-{{workflow.parameters.repo}}` (`k8s/devops/workflowtemplate-roadmap-intake.yaml:45`) and `task-{{workflow.parameters.repo}}` (`k8s/devops/workflowtemplate-roadmap-task.yaml:41`). They do not change with the item number.

The issue records 12 to 177 lock-name series in `argo_workflows_locks_taken_total` and a controller working set that grows from about 60 MiB to 146 MiB over 4 days on controller `v4.1.7` (#10858). Argo Workflows `v4.1.7` substitutes expression tags in the whole execution spec before `syncManager.TryAcquire` reads `execWf.Spec.Synchronization` (`workflow/controller/operator.go:4802`, `util/template/expression_template.go:244`), and registers `asInt` for expressions (`util/expr/env/env.go:23`). A mutex name can therefore use an integer expression of a workflow parameter without a new parameter in the Service or in any admission policy.

## Goals / Non-Goals

**Goals:**

- Bound the number of mutex names that the roadmap Workflows use to 16 shards for each repository and row.
- Keep the existing lock behavior for one item: two Workflows of one item use the same shard and do not run at the same time.
- Keep the change in the WorkflowTemplates and the lock-name helper; change no Service workflow argument and no admission policy.

**Non-Goals:**

- Upgrading Argo Workflows to `v4.1.8` or changing its chart pin in `dan-petty/homelab`.
- Sharding `intake` or `task`; those mutexes hold no item.
- Replacing Argo mutexes with a Valkey lease.

## Decisions

### D1. Use 16 shards per repository and row, from item modulo 16

A mutex name becomes `<row>-<lock>-shard-<k>` (or `item-<repo>-shard-<k>` for `devops-cli-noop`), where `<k>` is the item number modulo 16, `0` to `15`. The shard is derived from the item number, so two Workflows of one item always share a shard and still serialize. The maximum is 16 names for each repository and each of the 5 rows that name an item. `roadmap-intake` and `roadmap-task` keep one name per repository.

The `shard-` token is part of the name. A name without it, such as `item-example.devops-cli-10`, would have the same spelling as an old per-item lock name for item 10, and a lock or metric entry could not be told apart.

### D2. Evaluate the shard in the template with an Argo expression

The mutex name uses `{{=asInt(workflow.parameters.item) % 16}}`. Argo `v4.1.7` runs `substituteGlobalVariables` (`workflow/controller/operator.go:4802`) on `execWf.Spec`, and `synchronization` is part of that spec. `template.Replace` evaluates expression tags with `expr` (`util/template/expression_template.go:244`), and `asInt` is registered in `util/expr/env/env.go:23`. The existing `workflow.parameters.item` value is set in `setGlobalParameters` (`workflow/controller/operator.go:679-712`) before the substitution.

This avoids adding a `shard` parameter to the five WorkflowTemplates, to `alternatives_workflow_arguments`, `refine_workflow_arguments`, `intake_workflow_arguments`, `stage_workflow_arguments`, `implement_workflow_arguments` and `devops-cli-noop` submissions. It also keeps `roadmap-service-workflows` unchanged (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:36-42`).

### D3. Keep `RepoRef.lock_name` aligned with ADR 0022

`RepoRef.lock_name` (`src/devops_cli/github/repo_ref.py:198`) documents the Argo mutex name and ConfigMap key form of ADR 0022 section 4 and is covered by `tests/github/test_repo_ref.py:192-216`. Change it to return `-shard-<item % 16>` for a row with an item and keep the suffix off a row with no item. No production caller reads it today (`grep -rn "lock_name" src/` prints only `repo_ref.py`), so this keeps the one repository-reference rule true and costs one small test and helper edit.

### D4. Update the documents and specs that name the old form

`docs/adr/0022-...md` section 4 is the rule for lock names. Amend it to the sharded form and add a Status History line. Update the two `docs/CLUSTER.md` bullets that name `item-<owner>.<name>-<n>` (`docs/CLUSTER.md:93`, `docs/CLUSTER.md:106`) and the no-op description in `k8s/README.md:85`. The four capability requirements that name the template mutexes get MODIFIED deltas; `argo-workflow-templates` also gets an ADDED requirement that bounds all item mutex names and names the 7-day live check.

## Rejected alternatives

- **One mutex per repository and row for the item rows.** It bounds names, but it serializes items that can run at the same time. The semaphores already allow 2 units at once (`k8s/devops/configmap-roadmap-limits.yaml:8-11`: `agent: "2"`, `refine: "2"`), and the model-job limit is 2 (`DEFAULT_ROADMAP_MODEL_JOBS` in `src/devops_cli/config/defaults.py:1242`). A per-repository item mutex would reduce concurrency between items of one repository.
- **Upgrade Argo Workflows to `v4.1.8` only.** `argoproj/argo-workflows#17629` (closed as merged, in `v4.1.8`) drops idle sync locks from memory, so it addresses the leak. It does not bound the lock names or the metric labels, and this repository has no Argo chart pin to change (`git ls-files k8s | grep argo-workflows` lists only `k8s/devops/workflowtemplate-argo-artifacts-test.yaml`). The documented cluster controller is `v4.1.7` (`k8s/README.md:116`). The sharded names work with both versions and do not require waiting for the upstream release to reach the cluster.
- **Name the shard `-<k>` without `shard-`.** It collides with old per-item names: old `item-example.devops-cli-10` and new shard 10 have the same string (`k8s/devops/workflowtemplate-roadmap-implement.yaml:45`). A rollout could mix them, and `argo_workflows_locks_taken_total{lock_name=...}` would not separate them.
- **Add a `shard` Workflow parameter from the Service.** It needs a change to every argument builder and to each manually submitted `devops-cli-noop`, and it expands the parameter contract of the templates. The expression of D2 keeps the contract unchanged.

## Risks / Trade-offs

- **Shard collisions:** two different items of one repository and row that map to the same shard wait for each other. With 16 shards and the existing semaphores (`agent: "2"`, `refine: "2"`, `research: "1"`, `task: "1"`, `triage: "1"` in `k8s/devops/configmap-roadmap-limits.yaml:8-13`), the added wait is small and the behavior stays correct.
- **Rollout boundary:** a Workflow created before the template sync holds the old per-item name, and a new Workflow of the same item holds the new shard name. The Service lists live units before a create, and the window is one deployment. The `-shard-` token keeps old and new metric series distinct.
- **Non-numeric item:** `asInt` needs a numeric item. The five templates with a sharded mutex require the item parameter, and `devops-cli-noop` measurement commands pass numeric issue numbers (`k8s/README.md:91-111`). `intake` and `task`, where the item may be empty or is not part of the lock, stay per-repository.
- **Old controller map entries remain until restart:** with `v4.1.7`, entries for old per-item names stay in the controller until it restarts. New items use only the shard names, so the set stops growing. A rollout restart of `deployment/argo-workflows-workflow-controller` in namespace `argo-workflows` (`k8s/README.md:105`) clears the old entries.

## Migration Plan

1. Merge the change. Argo CD syncs Application `devops` and updates the five WorkflowTemplates in namespace `devops`; no data or Secret changes.
2. Existing Workflows keep their old mutex names until they end. New Workflows use the shard names.
3. Optionally run `kubectl rollout restart deployment/argo-workflows-workflow-controller -n argo-workflows` after the sync to drop the old per-item map entries from the controller.
4. Rollback is a revert of the commit and a sync. The per-item names return, and the controller map grows again until the next fix or controller restart.

## Open Questions

None. Whether the homelab repository moves its Argo Workflows chart to `v4.1.8` is outside this change; the sharded names work with `v4.1.7` and `v4.1.8`.
