# Design

## Context

See proposal.md (Why). The current state that shapes the approach:

- Step `plan-stack` runs two commands and gives their exit codes back to Argo:
  `timeout 900 devops tf drift "$stack" || drift_rc=$?`, then
  `timeout 900 devops tf plan "$stack" -detailed-exitcode -lock=false || plan_rc=$?`, then
  `exit "$plan_rc"` and `exit "$drift_rc"`
  (`k8s/devops/workflowtemplate-github-settings-drift.yaml:143-150`). A copy of those lines with
  children that exit `2` exits `2`.
- `devops tf drift` exits `2` for drift and `1` for a failed check (`devops_cli.tf.analysis.drift_exit_code`,
  `src/devops_cli/tf/analysis.py:583-597`). `devops tf plan` keeps the exit code of its `tofu`
  child (`src/devops_cli/tf/analysis.py:69-83`).
- `GitHubSettingsDriftFailed` selects `phase="Failed"`
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:776-781`) and its summary says the check
  "failed or found drift" (`:786`).

## Goals / Non-Goals

**Goals:**

- One exit-code rule for the nightly monitor of a stack: drift is a passing check, a failed check
  fails the step.
- The rule is offline-testable, so pytest proves it (`openspec/config.yaml:30`).
- A person who reads the log keeps both the refresh-only drift report and the full plan.

**Non-Goals:**

- The exit codes of `devops tf drift`, `devops tf plan` and `devops tf converge` do not change.
- The alert expression of `GitHubSettingsDriftFailed` does not change, and so does not change the
  `phase="Error"` coverage of `ArgoWorkflowFailed`
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:752-758`).
- No new tool enters the runner image.

## Decisions

### The exit-code rule is the command `devops tf drift-stack`

`devops tf drift-stack <directory>` prints the read-only drift report of `devops tf drift`, prints
the detailed plan of `tofu plan -detailed-exitcode -lock=false`, and exits `0` when the drift
report exits `0` or `2` and the plan exits `0` or `2`, else `1`. Step `plan-stack` calls that
command and holds no branch:

```sh
timeout 900 devops tf init "$stack"
timeout 1200 devops tf drift-stack "$stack"
```

The drift report and the plan run, in that order. A drift report that exits `1` stops the command
with exit `1` and prints its error, because a state read that failed makes the plan fail too. A
plan that exits with a code other than `0` or `2` prints its error lines and exits `1`; a plan
that exits `2` prints the plan and a line that the plan holds changes and the check passed.

The command reuses the existing bodies: the body of `devops tf drift` becomes a helper that
returns the exit code of the report instead of raising `typer.Exit`, and the guard and the child
environment stay `_prepare_tf_stack_run(target, action="plan", dry_run=False)` and
`tf_child_env(target, extra=...)` (`src/devops_cli/commands/tf.py:908-909`).

The detailed plan runs through `run_subprocess(..., check=False)` and not through `_run_tofu`:
`_run_tofu` raises `SubprocessError` for a child that exits `2` and puts the plan text into its
message (`src/devops_cli/tf/analysis.py:69-83`), which makes the log hold the line
`tofu plan stopped with exit code 2` for a normal result. `openspec/specs/tf-passthrough/spec.md:83`
names each command that raises through `_run_tofu`, and this command stays out of that set.

Every failed check gives exit `1`, which is the code that `devops tf drift` gives for a failed
check (`src/devops_cli/tf/analysis.py:588-594`).

### A new command, not an option on `devops tf drift`

`devops tf drift` runs one plan, the refresh-only plan of `read_plan_drift`
(`src/devops_cli/tf/analysis.py:681-688`). An option on it would still leave the step with
`devops tf plan -detailed-exitcode -lock=false` and its exit code `2`, which the step could only
map in a shell branch. The new command owns both plans and their one exit rule. Its class is
`@dry_run_class("no-external-request")`, as `devops tf drift` (`src/devops_cli/commands/tf.py:865`),
and it takes no `--json` or `--format`: `tests/commands/test_cli_format_adoption.py:189-192`
asserts the count `125` of `CONST_CLI_VALUE_COMMANDS`, and the command serves the Workflow log.

### The timeouts keep their order

Init keeps 900 s and the check takes 1200 s, so 900 + 1200 = 2100 s stays below the step timeout,
which goes from 1800 s to 2400 s, below `activeDeadlineSeconds` 3600. The nested order
`tofu` < step < `activeDeadlineSeconds` of `openspec/specs/github-settings-drift/spec.md:14` stays
true. Each `tofu` child is also bounded by `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`
(`src/devops_cli/config/defaults.py:435`), 1800 s, which the outer `timeout 1200` cuts first.

### The alert keeps its expression and its phase rule

The rule already reads `phase="Failed"` alone. When a run with drift ends `Succeeded`, the phase
`Failed` can only come from a check that failed or from step `resolve-stacks`, so the expression
stays. Only the text of the annotations changes: the summary names a check that failed, and the
description names the failed check and the `resolve-stacks` failure and says that a run that
found drift ends `Succeeded`.

## Rejected alternatives

- **Map exit code 2 to 0 in the shell of step `plan-stack`.** The rule would stay in
  `k8s/devops/workflowtemplate-github-settings-drift.yaml:147-150`, and no test may assert it:
  `openspec/config.yaml:30` forbids a test that reads a manifest, and a scenario of a manifest
  names a validator command. The issue asks for a test that proves the exit code.
  `openspec/changes/archive/2026-12-10-9284-settings-drift-guard/tasks.md` moved the inline Python
  filter of `resolve-stacks` into `devops tf drift-stacks` for the same reason.
- **Make `devops tf drift` or `devops tf plan` exit 0 on drift for every caller.** Both exit codes
  are contracts: `openspec/specs/tf-drift/spec.md:29` fixes exit `2` as the drift verdict, and
  `tests/commands/test_tf.py:194-205` holds that `devops tf plan -detailed-exitcode` exits `2`
  when the plan holds changes (the run printed `3 passed`).
- **Propagate the exit code of the failed child from `devops tf drift-stack`.** A reader of the
  log would see `2` for a plan that exited `2`, which is the drift verdict of `devops tf drift`
  (`src/devops_cli/tf/analysis.py:583-597`). Exit `1` for each failed check, as
  `drift_exit_code` gives (`src/devops_cli/tf/analysis.py:588-594`).
- **Alert when the phase is `Error` only.** Argo reports a `main` container that exits non-zero as
  `Failed`, not `Error`: `openspec/specs/github-settings-drift/spec.md:58` records a live
  `plan-stack` node that ended `Failed` with `main: Error (exit code 2)`. The alert would fire on
  no failed check. `ArgoWorkflowFailed` already covers both phases
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:752-758`).
- **Adopt snyk/driftctl for the check.** The alternatives check of #10283 gives the verdict
  `partly`: no OpenTofu state, no schedule, no Argo Workflow, no correction. The runner image
  holds no `driftctl`; `grep -rn driftctl Dockerfile k8s/ src/ | wc -l` gives `0`.

## Risks / Trade-offs

- [The alert stays quiet when a run finds drift] → By design: the drift is visible in the log of
  the run that ends `Succeeded`, and the apply step after the merge corrects it.
- [A plan that exits `2` for a reason other than changes passes the check] → `2` means that the
  plan ran and found changes; the code of the drift report already reads `0` and `2` as a plan
  that ran (`src/devops_cli/tf/analysis.py:697`) and `drift_exit_code` gives `1` for a failed or
  unknown check (`:588-594`).
- [The check takes longer, because one command starts two plans] → The outer `timeout 1200` cuts
  it, and a cut exits `124`, which fails the step and fires the alert.
- [A person reads the two lines of the step shell in a run that predates the release] → The
  post-merge check in tasks.md reads the newest run after the release and the image digest pin.

## Open Questions

- `GitHubSettingsDriftFailed` selects `phase="Failed"` alone, so a Workflow that Argo ends in
  `Error` fires `ArgoWorkflowFailed` and not this alert. Widen the selector to `Failed|Error` in a
  later item if a person wants the drift alert for that case. It changes no decision of this
  change.
