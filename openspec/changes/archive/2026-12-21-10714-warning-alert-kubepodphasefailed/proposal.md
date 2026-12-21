# Proposal

## Why

Warning alert `KubePodPhaseFailed` is reported active for 293 minutes for the pod `devops-cli-alternatives-devops-cli-10685-00e22422dd-alternatives-1519657461` of namespace `devops`, which ran the alternatives check of item 10685 (#10714). The pod is in the phase Failed, and no Job owns it. It is the pod of an Argo Workflow of template `roadmap-alternatives`.

Cause: the alternatives job exits 1 when it wrote no check, also when every failure it recorded is a refused result with no infrastructure cut. `raise_for_failed_checks` raises `RoadmapAlternativesError` (`src/devops_cli/roadmap/alternatives.py:2457-2471`), which carries the exit status 1 (`src/devops_cli/exceptions/base.py:48`), the container `publish` of the pod ends with that status (`src/devops_cli/commands/roadmap_jobs.py:344-345`), Argo marks the pod Failed, and the alert reports the pod after 15 minutes. A refused result is the normal result of the quality guard of this job, and the result line already says so: `result=refused`, `infra=false`.

## What Changes

- The alternatives job exits 0 when it tried items, wrote no check, and each failure it recorded is a refused result with no infrastructure cut: the job result line of the failure holds `result=refused` and `infra=false`.
- The result line keeps `result=refused`, the reason code and `infra=false`, and the job record of the item keeps the failure (`alternatives.failed_at`, `alternatives.failed_error`, `alternatives.failed_reason`).
- The alternatives job stays at exit status 1 when at least one failure it recorded is an infrastructure cut: the result line holds `infra=true`, as for a failed model call of the class `provider` or a pod over its memory limit (`oom`).
- The alternatives job stays at exit status 1 when at least one failure it recorded is not a refused result, also when `infra` is `false`: the result line holds `result=failed`, as for a failed read of the tools in use (`HTTPStatusError`).
- The `refused` result of a failure comes from one predicate in `src/devops_cli/roadmap/alternatives.py`, which the result line and the exit status both read, so the two cannot disagree.
- The docstring of `RoadmapAlternativesError` states the narrower rule, and `docs/ERRORS.md` holds the new sentence that `uv run devops docs generate` writes from it.
- `docs/roadmap/alternatives.md:219` states the new rule of the exit status, and the comment of `retryStrategy` in `k8s/devops/workflowtemplate-roadmap-alternatives.yaml:92-93` says that a refused result with no infrastructure cut ends the pod Succeeded.
- The alert `KubePodPhaseFailed`, its rule and its thresholds do not change. The rule lives in the environment tree of dan-petty/homelab, and this checkout holds no copy of it. The WorkflowTemplate keeps its containers, its `retryStrategy`, its `ttlStrategy` and its `podGC`.
- The exit status of a `devops` command is behavior that a consumer of the command relies on, so the change carries a spec delta: 3 added requirements in `roadmap-alternatives/run` and 1 modified requirement in `roadmap-alternatives/verdicts`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-alternatives/run`: the added requirements "A refused alternatives result with no infrastructure cut exits zero", "An infrastructure cut fails the alternatives job" and "A failure that is not a refused result fails the alternatives job" state the exit status of the command for each kind of failure that wrote no check.
- `roadmap-alternatives/verdicts`: the modified requirement "The job refuses a reply with a source no tool returned" keeps its rule of the refusal and now fails a run that wrote no check only when at least one failure is an infrastructure cut or is not a refused result.

## Impact

- Source: `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/exceptions/roadmap.py`.
- Tests: `tests/roadmap/test_roadmap_alternatives_job_result.py`, `tests/roadmap/test_roadmap_alternatives_publish.py`.
- Documents and manifests: `docs/roadmap/alternatives.md`, `docs/ERRORS.md` (written by `uv run devops docs generate`), `k8s/devops/workflowtemplate-roadmap-alternatives.yaml` (one comment).
- Specs: `openspec/specs/roadmap-alternatives/run/spec.md`, `openspec/specs/roadmap-alternatives/verdicts/spec.md`.
- No change to the form of the job result line, the classes of `INFRA_CLASSES`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/alternatives_phases.py`, `src/devops_cli/commands/roadmap_jobs.py`, the job grade or the row counters. No new dependency, setting or egress.

## Feasibility

**Premise verdict:** holds

- The alternatives job has one place that sets its exit status for a failed round: `raise_for_failed_checks` (`src/devops_cli/roadmap/alternatives.py:2457-2471`), called from the phase `publish` of the one-item pod (`src/devops_cli/commands/roadmap_jobs.py:344-345`) and from the command without phases (`:456-457`). `RoadmapAlternativesError` gives no `exit_code` of its own (`src/devops_cli/exceptions/roadmap.py:232-253`), so it takes `CONST_EXIT_FAILURE` = 1 (`src/devops_cli/exceptions/base.py:48`), and `_exit_on_failure` ends the process with it (`src/devops_cli/commands/roadmap_shared.py:48-54`).
- The pod is the pod of a Workflow of template `roadmap-alternatives`, which runs `prepare` and `agent` as init containers (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:100`, `:177`) and `publish` as its main container (`:239-252`, with `--phase publish`). No Job owns that pod. The template keeps a pod 691200 seconds (8 days) after a failure and 3600 seconds after a success (`:56-58`), which matches the 293 minutes of the alert.
- The result line of a refused result comes from `_log` (`src/devops_cli/roadmap/alternatives.py:2412-2417`): `refused` when `error_class` is `RefusedReply` or `reason_code` is set, and `failed` for another failure. `infra` comes from `failure_class in INFRA_CLASSES` (`src/devops_cli/roadmap/job_result.py:264-273`, `:615`). A refused reply has no `failure_class`, so its line holds `infra=false`.
- A probe of `raise_for_failed_checks` over a plan with one `CheckFailure` of each kind, built with the in-memory store and `AlternativesWriter._log` (a scratch script under `.data/agent/scratch/`), prints on the base of this branch:
  `refused reply (url): result=refused infra=false class=none reason=url -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)`;
  `stopped run (output limit): result=refused infra=false class=none reason=output_limit -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)`;
  `model call failed: result=failed infra=true class=provider reason=ModelHTTPError -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)`;
  `inventory read failed: result=failed infra=false class=none reason=HTTPError -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)`.
- The two kinds of the fault are the ones that the comment of the issue names: a run that stopped before any reply (reason code `output_limit` from `_stopped_failure`, `src/devops_cli/roadmap/alternatives.py:1810-1841`) and a reply that names a tool whose facts no tool read (reason code `no_facts`, `alternatives.py:1202`, built at `:1675-1684`). The phase `agent` writes the reason code of a stopped run into `out/result.json` (`src/devops_cli/roadmap/alternatives_phases.py:801`), and the phase `publish` reads it back (`:982`). Both failures have `failure_class` None, so both log `result=refused` and `infra=false`.
- The alert rule is not in this checkout: `git grep -n KubePodPhaseFailed` finds no rule, no dashboard and no document that holds it. The alert keeps its rule in the environment tree of dan-petty/homelab, and this change moves the exit status of the job that ends the pod Failed.
- Alertmanager reported the alert as firing when this run started. This checkout has no cluster credential, so this plan does not read the pod. The post-release agent check in the tasks reads the Workflow and the alert of the next refused alternatives run.
- No merged change names the alert (the merged-change list of the run is empty), and `openspec/changes/` holds no active change that touches `roadmap-alternatives/run` or `roadmap-alternatives/verdicts`.
- One pull request.

## Existing Tool Considered

The alternatives check in the issue body of 2026-12-19 gave the verdict `none` and found no tool: the issue is an incident alert record for a failed pod, and the search found no library that fits the need. No tool sets the exit status of this command: `kubectl` and Argo read the exit status that the container gives, and the alert reads the pod phase that the kubelet sets. The change edits the exit-status rule of the alternatives job, which is an existing function of this repository (`raise_for_failed_checks`, `src/devops_cli/roadmap/alternatives.py:2457-2471`), and adds tests. Cost to build and test this change: about 8,000 tokens; to keep and fix it: about 1,000 tokens each year; elapsed time: about 30 minutes. Internal code deleted: none.
