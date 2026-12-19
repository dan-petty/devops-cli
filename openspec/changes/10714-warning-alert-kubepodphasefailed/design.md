# Design

## Context

See `proposal.md` - Why for the alert and the fault. The facts that shape the approach:

- The exit status of the alternatives command for a round that wrote no check comes from one function, `raise_for_failed_checks` (`src/devops_cli/roadmap/alternatives.py:2457-2471`). Two call sites use it: the phase `publish` of the one-item pod (`src/devops_cli/commands/roadmap_jobs.py:344-345`) and the command without phases (`:456-457`). Both run it inside `_exit_on_failure`, which ends the process with `exc.exit_code` (`src/devops_cli/commands/roadmap_shared.py:48-54`).
- The pod ends with the exit status of its main container `publish` (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:239-252`). Argo keeps a failed pod 691200 seconds and a successful pod 3600 seconds (`:56-58`).
- The result line of a failure and its exit status read different expressions today: `_log` derives `result=refused` or `result=failed` (`alternatives.py:2412-2417`), and `log_job_result` derives `infra=` from `failure in INFRA_CLASSES` (`src/devops_cli/roadmap/job_result.py:615`, classes at `:264-273`).

## Goals / Non-Goals

**Goals:**

- The pod of an alternatives run that ends with a refused result and no infrastructure cut ends `Succeeded`, and the alert `KubePodPhaseFailed` stops for that cause.
- The exit status of the command agrees with the result line of each failure, through one predicate.

**Non-Goals:**

- The alert rule, its expression and its thresholds; the WorkflowTemplate spec (containers, `retryStrategy`, `ttlStrategy`, `podGC`).
- The fields of the job result line, the classes of `INFRA_CLASSES`, the job grade of the row and its counters.
- The phases `prepare` and `agent`, and the write path of `alternatives_phases.py`.

## Decisions

### D1: Exit 0 when each failure of the round is a refused result with no infrastructure cut

`raise_for_failed_checks` returns before it raises when the round checked no item, recorded at least one failure, and `all(_refused_failure(f) and not _infra_cut(f) for f in plan.failures)`. Every other round that reaches the function keeps the error and the exit status 1.

The predicate is the two fields of the line, not a new rule:

| `CheckFailure` | line | exit status |
| :--- | :--- | :--- |
| refused reply (`url`, `no_facts`, `marker`, `skip_only`, …) | `result=refused infra=false` | 0 |
| stopped run (`timeout`, `output_limit`, …) | `result=refused infra=false` | 0 |
| failed model call (`provider`) | `result=failed class=provider infra=true` | 1 |
| failed read of the tools in use (`HTTPStatusError`) | `result=failed infra=false` | 1 |

A probe of `raise_for_failed_checks` over a plan with one `CheckFailure` of each kind on the base of this branch, built with `InMemoryRoadmapStore` and `AlternativesWriter._log` (scratch script under `.data/agent/scratch/`), prints:

```
refused reply (url): result=refused infra=false class=none reason=url -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)
stopped run (output limit): result=refused infra=false class=none reason=output_limit -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)
model call failed: result=failed infra=true class=provider reason=ModelHTTPError -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)
inventory read failed: result=failed infra=false class=none reason=HTTPError -> exit 1 (ROADMAP_ALTERNATIVES_FAILED)
```

After D1 the first two rows keep their fields and exit 0, and the last two keep exit 1.

### D2: One predicate gives `refused` to the line and to the exit status

The inline expression of `_log` moves into a module function, and `_log` calls it:

```python
def _refused_failure(failure: CheckFailure) -> bool:
    """Whether the result line of `failure` holds `result=refused` (#10714)."""
    return (
        failure.error_class == CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR
        or failure.reason_code is not None
    )


def _infra_cut(failure: CheckFailure) -> bool:
    """Whether the result line of `failure` holds `infra=true` (#10714)."""
    return failure.failure_class in INFRA_CLASSES
```

`_infra_cut` is the expression that `log_job_result` writes to the line (`src/devops_cli/roadmap/job_result.py:615`: `f"infra={str(failure in INFRA_CLASSES).lower()}"`), and `INFRA_CLASSES` comes from the module that `alternatives.py` already imports (`alternatives.py:209`). `failure.failure_class` is `FailureClass | None` (`alternatives.py:836`), and the `in` test on `None` returns `False`; mypy strict accepts the expression because `job_result.py:615` holds the same one.

### D3: The line, the job record and the error stay as they are

The result line keeps its fields, so the readers of the line, the dashboard ratio and the job grade do not change: `refused` is still not a success result. The job record of the item keeps the failure the round recorded (`alternatives_phases.py:933-947`, the marks `alternatives.failed_at`, `alternatives.failed_error` and `alternatives.failed_reason`). `RoadmapAlternativesError` keeps its error code `ROADMAP_ALTERNATIVES_FAILED`, its `failed_items` and its message (`src/devops_cli/lang/en/messages.py:3537-3540`). The first paragraph of its docstring states the narrower rule, and `uv run devops docs generate` writes that paragraph into `docs/ERRORS.md:134` (`catalog_description`, `src/devops_cli/docs/generator.py:1227-1234`).

The message keeps the sentence "the check failed for each of the {count} item(s) it tried" and names each skipped item with its own reason. A round that raises now holds at least one failure that is an infrastructure cut or is not a refused result; a refused failure of the same round appears with its own reason. Rewording the message would change a string that tests and operators read, and this change does not need it.

### D4: The alert, the WorkflowTemplate and the retry rule stay

`git grep -n KubePodPhaseFailed` in this checkout finds no alert rule, no dashboard and no document: the rule lives in the environment tree of dan-petty/homelab. This change moves the exit status that ends the pod `Failed`, so the rule reports the pod for its true cause again. The `retryStrategy` of the template retries exit code 75 only (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:94-99`), so a refused result that exits 0 is not retried, as it was not retried at exit 1.

Two sentences follow the new rule: the exit-status sentence of `docs/roadmap/alternatives.md:219` and the comment of `retryStrategy` at `k8s/devops/workflowtemplate-roadmap-alternatives.yaml:92-93`, which said that a refusal fails at once.

## Rejected alternatives

- **Skip alternatives pods in the rule of the alert.** The rule is not in this checkout: `git grep -n KubePodPhaseFailed` finds no rule file, and the name appears only in archived proposals under `openspec/changes/archive/`. The exclusion would also hide a real fault of an alternatives pod, which still exits 1: a failed model call of the class `provider` (`infra=true` in the probe).
- **Exit 0 for every round that wrote no check.** Then a failed model call (`result=failed class=provider infra=true`) and a failed read of the tools in use (`result=failed infra=false`) end the pod `Succeeded`, and no alert reports the fault: `raise_for_failed_checks` becomes dead code and the two probe rows keep no signal.
- **Keep exit 1 and delete the pod, as the runbook says.** The alert fires 15 minutes after the pod enters `Failed`, and the template keeps a failed pod 691200 seconds (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:58`). The alert stays active for each refused run, as for the 293 minutes of this incident, and an operator reads a pod of a run that did its work.
- **Raise the threshold of the alert or silence it.** The alert is a warning at 15 minutes, and the pod still ends `Failed` and stays 8 days; the signal is lost for the faults that this change keeps at exit 1.
- **Give the exit status its own reading of the failure.** A second expression of `refused` beside the one of `_log` can drift from the line: the line says `result=refused` while the exit status says otherwise. D2 gives both one predicate.

## Risks / Trade-offs

- [The pod of a refused round leaves the cluster] → with `Succeeded`, `ttlStrategy.secondsAfterSuccess: 3600` (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:57`) ends the Workflow after 1 hour, and `podGC.strategy: OnWorkflowSuccess` (`:59-60`) removes the pod. An operator and the post-release check read the Workflow phase and the result line in the cluster logs, and read the pod only while it exists.
- [A failure that is not a refused result still exits 1 and still ends the pod `Failed`] → intended: the alert reports a fault of the job or of the infrastructure. This plan does not change those failures.
- [The message `alternatives_failed` names a refused item under "the check failed for each of the {count} item(s)"] → the message names each item with its own reason beside it. D3 keeps the message; a later change can reword it.
- [Issue #10786, open, plans to measure and return other fixable alternatives codes] → the exit status reads the same predicate as the line, so a reason code that #10786 adds reads `result=refused` and exits 0 with no change here. A code that #10786 adds without `reason_code`, and with `result=failed`, keeps exit 1.

## Migration Plan

None: no manifest, setting or data changes. The fix is live in the next `service` image of `ghcr.io/dan-petty/devops-cli/service`, which the WorkflowTemplate pulls (`k8s/devops/workflowtemplate-roadmap-alternatives.yaml:240`). A rollback restores exit 1 for refused results and the alert returns with the next refused run.

## Open Questions

- The comment of the issue asks a person whether a refused result exits 0 or the alert skips alternatives pods. The design of the issue and this change answer: exit 0, and the alert keeps its rule. A receiver of the alert expects the alert for a pod that no Job owns in the phase `Failed`; after this change it sees no such pod for a refused run.
- Whether a refused run needs a pod that stays longer than the success TTL of 1 hour for a person to read. The tasks read the Workflow phase and the alert, and read the pod while it exists. A longer `ttlStrategy` is outside this change.
