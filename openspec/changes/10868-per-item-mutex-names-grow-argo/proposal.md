# Proposal

## Why

The Argo Workflows controller keeps an entry for every mutex name that it sees, and the roadmap WorkflowTemplates create a new mutex name for each item. The controller working set grew from about 60 MiB to 146 MiB in 4 days and reached 94% of the 162 MiB limit that #10444 closed, 2026-12-17; the lock-name count in `argo_workflows_locks_taken_total` grew from 12 to 177 in the same period (#10858).

## What Changes

- Replace the per-item mutex name in each of the 5 WorkflowTemplates that names `workflow.parameters.item` with a fixed sharded name. Each template uses 16 shards for each repository and row, selected by the item number modulo 16, in the form `<row>-<lock>-shard-<k>` (`item-<lock>-shard-<k>` for implement, stage and noop, `refine-...` and `alternatives-...` for those rows). The changed templates are `workflowtemplate-devops-cli-noop.yaml`, `workflowtemplate-roadmap-implement.yaml`, `workflowtemplate-stage.yaml`, `workflowtemplate-roadmap-refine.yaml` and `workflowtemplate-roadmap-alternatives.yaml`.
- Keep the 2 per-repository mutexes `intake-{{workflow.parameters.repo}}` and `task-{{workflow.parameters.repo}}`. Their names contain no item, so they do not grow with each item; they grow only when a repository is added to the configuration.
- Change `RepoRef.lock_name` to give the same sharded form for a row with an item, and update its tests.
- Amend the ADR 0022 lock-name rule, the WorkflowTemplate and controller descriptions, and the affected capability specs.

## Capabilities

### New Capabilities

None. The change modifies the behavior of existing WorkflowTemplates and of `RepoRef.lock_name`.

### Modified Capabilities

- `argo-workflow-templates`: the no-op template uses the sharded mutex name, and a new requirement bounds the item mutex names of all WorkflowTemplates in `k8s/devops` and requires the post-release 7-day live check.
- `roadmap-refine-pods`: the refine WorkflowTemplate uses the sharded item mutex.
- `roadmap-stage/job`: the stage WorkflowTemplate uses the sharded item mutex.
- `roadmap-implement-job/runner-job`: the implement WorkflowTemplate uses the sharded item mutex.

## Impact

- `k8s/devops/workflowtemplate-devops-cli-noop.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/workflowtemplate-roadmap-refine.yaml` and `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`.
- `src/devops_cli/github/repo_ref.py` and `tests/github/test_repo_ref.py`; existing template assertions in `tests/k8s/test_k8s_cluster_job.py` and `tests/k8s/test_roadmap_refine_template.py`.
- `docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md`, `docs/CLUSTER.md` and `k8s/README.md`.
- The Argo Workflows controller in namespace `argo-workflows`: new mutex names are bounded to at most 16 shards for each repository and row. The repository and row decide the prefix; the item decides only the shard.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the repository and the running controller:

- `grep -nE 'name: ".*workflow\.parameters\.item' k8s/devops/workflowtemplate-*.yaml` prints 5 mutex definitions, in `workflowtemplate-devops-cli-noop.yaml:26`, `workflowtemplate-roadmap-alternatives.yaml:44`, `workflowtemplate-roadmap-implement.yaml:45`, `workflowtemplate-roadmap-refine.yaml:42` and `workflowtemplate-stage.yaml:69`. Each name grows with the item number.
- `grep -nE 'name: "(intake|task)-\{\{workflow\.parameters\.repo\}\}"' k8s/devops/workflowtemplate-*.yaml` prints the 2 per-repository definitions, `workflowtemplate-roadmap-intake.yaml:45` and `workflowtemplate-roadmap-task.yaml:41`. They hold no item number.
- `#10858` is open and records the controller working set from about 60 MiB to 146 MiB, the 7-day maximum of 153 MiB, and `count(argo_workflows_locks_taken_total)` from 12 to 177 while the pod runs. `k8s/README.md:116` records the controller at `v4.1.7`.
- Argo Workflows `v4.1.7` evaluates expression tags in the whole workflow spec before the lock is acquired: `workflow/controller/operator.go:4802` (`substituteGlobalVariables`) marshals `execWf.Spec`, which includes `synchronization`, and calls `template.Replace`; `util/template/expression_template.go:244` evaluates `{{=...}}` expressions, and `util/expr/env/env.go:23` registers `asInt`. So `{{=asInt(workflow.parameters.item) % 16}}` in a mutex name needs no new Workflow parameter.
- The upstream fix in `argoproj/argo-workflows#17629` (closed as merged, in `v4.1.8` released 2026-12-18) deletes idle lock entries from the controller map. This repository holds no Argo Workflows chart or image pin (`git ls-files k8s | grep argo-workflows` lists only `k8s/devops/workflowtemplate-argo-artifacts-test.yaml`), the cluster documented here runs `v4.1.7`, and the sharded names also bound the metric labels. The template change works with both controller versions.

Not confirmed in this plan: a live heap profile of the controller was not collected, and the 7-day flat working set is a post-merge check. The lock-name count and the working-set series of `#10858` plus the 5 per-item definitions in the templates confirm the cause.

## Existing Tool Considered

The alternatives check of `#10858` records verdict `none` and tool `none`: no open, maintained tool or library provides a bounded lock-name set or replaces Argo mutexes for this need. Upstream Argo Workflows `v4.1.8` contains the idle-lock cleanup of `argoproj/argo-workflows#17629` (closed as merged), but it neither bounds the mutex names nor is its chart pin in this repository. The change instead edits five WorkflowTemplates and one helper. Estimated build cost: about 8,000 tokens and under 1 hour, with no new dependency and no runtime service to maintain. Internal code deleted: none.
