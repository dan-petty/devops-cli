# Tasks

## Criteria

- The exit-code rule of the nightly check lives in the command `devops tf drift-stack`, and step
  `plan-stack` runs that command with no shell branch. `openspec/config.yaml:30` forbids a test
  that asserts a value of a manifest, so the test asserts the exit code of the command, and
  `argo-lint` and `uv run devops k8s lint k8s/devops` prove the manifest.
- The alert expression of `GitHubSettingsDriftFailed` does not change. Only its annotations and
  the promtool cases change, because a run with drift ends `Succeeded` after this change.
- No test of `src/` reaches a network, a cluster or a real scanner: the tests of the command
  double the `tofu` child with `process_fake` and leave `service.github_app.drift_check` false,
  so no installation token is minted.

## 1. The drift check of one stack is a command that passes on drift

Kind: behavior.

- [ ] 1.1 Add the tests below to `tests/k8s/test_github_settings_drift.py`. Each makes a stack root
      with `_github_stack_root`, sets `tf.stacks` to `[{path: tf/github/dan-petty, repo:
      dan-petty/infra}]` with `service.github_app.drift_check` false, answers the `tofu` children
      with `process_fake.answer` on `ProcessCall.argv`, and invokes `tf_app` with
      `["drift-stack", str(root)]`.
      (a) The check found drift: `tofu plan` with `-refresh-only` exits 2, `tofu show -json` for the
      state prints `{}`, `tofu show -json <plan file>` prints a `resource_drift` entry of a
      counted resource, and `tofu plan` with `-detailed-exitcode` exits 2 with the plan text
      `Plan: 0 to add, 1 to change, 0 to destroy.`. The command exits 0, and its output holds the
      address of the drifted resource and the plan text.
      (b) The check found no drift: both `tofu plan` children exit 0 and `tofu show -json` prints
      `{}`. The command exits 0.
      (c) The check failed: the drift report exits 0 and `tofu plan -detailed-exitcode -lock=false`
      exits 1 with the stderr line `Error: Failed to query available provider packages`. The
      command exits 1, and its output holds that error line. A second failure case makes `tofu
      plan -refresh-only` exit 1 with an error line: the command exits 1, and its output holds
      that error line.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/k8s/test_github_settings_drift.py`
- [ ] 1.2 In `src/devops_cli/commands/tf.py`, move the body of `tf_drift` (lines 891-943) into a
      helper `_emit_drift_report(target, resolved_format) -> int` that prints the report and
      returns the exit code, and let `tf_drift` raise `typer.Exit` for a code other than 0. Add
      the command `devops tf drift-stack <directory>` with `@dry_run_class("no-external-request")`
      and `help=HELP.tf.drift_stack`: it runs `_emit_drift_report(target,
      CONST_OUTPUT_FORMAT_TABLE)` and exits 1 when that gives 1; then it prints
      `MESSAGES.tf.plan_header`, runs `build_tf_plan_cmd(binary=_resolve_tf_binary(),
      extra_args=["-detailed-exitcode", "-lock=false"])` through `run_subprocess(...,
      check=False)` with `tf_child_env(target, extra=_prepare_tf_stack_run(target,
      action="plan", dry_run=False))`, and writes the stdout and the stderr of the child to the
      same streams. A child code of 0 prints `MESSAGES.tf.plan_success`; a code of 2 prints
      `MESSAGES.tf.drift_stack_plan_changes` and exits 0; any other code prints the error lines
      of the child (stderr, else stdout) with `print_error(..., prefix=False)` and exits 1. Add
      `drift_stack_plan_changes` to `TfMessages` in `src/devops_cli/lang/en/messages.py` and
      `drift_stack` next to `drift_stacks` in `TfCommandHelp`
      (`src/devops_cli/lang/en/help.py:1020`), which names exit 0 for a
      check that ran, exit 1 for a check that failed, and a plan with changes as a passing
      check. Do not add `--json`, `--format` or a `CONST_CLI_VALUE_COMMANDS` entry.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/k8s/test_github_settings_drift.py tests/commands/test_tf.py tests/tf/test_tf_analysis.py`
- [ ] 1.3 Regenerate the command documents for the new command, its help text and its message.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/commands/test_all_commands_help_dryrun.py tests/commands/test_cli_format_adoption.py`

## 2. The alert names a failed check, and its promtool cases hold it

Kind: manifests.

- [ ] 2.1 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, set the `summary` of
      `GitHubSettingsDriftFailed` (line 786) to `GitHub settings drift check failed`, and set its
      `description` (line 787) to name a check that failed, the failure of step `resolve-stacks`
      when no `tf/github/` stack resolves from `tf.stacks`, and that a run which found drift ends
      `Succeeded`. Keep the alert name, the expression and `for: 0m`.
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`
- [ ] 2.2 In `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, write the new
      `summary` and `description` into the `exp_annotations` of both `GitHubSettingsDriftFailed`
      cases (lines 96-122); they must match the rule text byte for byte. Rename the `Succeeded`
      case so that it names a run with drift or with no drift. Add the case `A Failed run of
      github-settings-drift older than one hour does not fire GitHubSettingsDriftFailed` with
      the series `argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",
      phase="Failed", exported_namespace="devops"}`, values `1x200`, `eval_time: 180m` and
      `exp_alerts: []`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/prometheus/test_k8s_monitoring_alerting.py -k "promtool_accepts_every_alert_rule or budget"`

## 3. Step plan-stack runs the command

Kind: manifests.

- [ ] 3.1 In `k8s/devops/workflowtemplate-github-settings-drift.yaml`, replace the lines from
      `drift_rc=0` to `exit "$drift_rc"` (lines 143-150) in the `args` of template `plan-stack`
      with `timeout 1200 devops tf drift-stack "$stack"`, and keep `timeout 900 devops tf init
      "$stack"` and the `python3 -c` clone line in the same `args[0]` string, because
      `tests/k8s/test_github_settings_drift.py:221-238` asserts the `ref` input there. Raise
      `timeout: "1800s"` of template `plan-stack` (line 126) to `timeout: "2400s"`, so 900 + 1200
      stays below the step timeout, below `activeDeadlineSeconds` 3600. Add a comment that
      `drift-stack` exits 0 on drift, so a run with drift ends `Succeeded` and
      `GitHubSettingsDriftFailed` fires only for a failed check (#10283). Update the header
      comment of the file (lines 1-3) to name `devops tf drift-stack`.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ ! git grep -nE 'devops tf (plan|drift) ' k8s/devops/workflowtemplate-github-settings-drift.yaml`
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/k8s/test_github_settings_drift.py`

## 4. The alerting table says what a failed run means

Kind: documents.

- [ ] 4.1 In the row of `GitHubSettingsDriftFailed` in `k8s/README.md` (line 321), state that a
      run that found drift ends `Succeeded`, so the alert fires only when the drift check failed
      or step `resolve-stacks` failed, with `#10283`. Keep the row one line whose last cell ends
      the line, because `tests/prometheus/test_k8s_monitoring_alerting.py:757-768` asserts each
      cell renders.
  - Verification: `$ git grep -n "#10283" k8s/README.md`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/prometheus/test_k8s_monitoring_alerting.py -k alerting_table`

## Workflow follow-up

- Pending an agent: after the release that holds the commit and the environment digest pin of the
  runner image, read the newest run of CronWorkflow `devops/github-settings-drift` after the first
  06:15 UTC run that uses the released image, within 7 days. Run
  `kubectl -n devops get workflowtemplate github-settings-drift -o yaml | grep -c "devops tf drift-stack"`,
  `kubectl -n devops get workflow <name> -o json | jq -r '.status.nodes[] | select(.displayName | startswith("plan-stack(")) | .phase'`,
  `argo -n devops logs <name>` and
  `kubectl -n devops get workflows -l workflows.argoproj.io/workflow-template=github-settings-drift -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.phase}{"\n"}{end}'`.
  Post in one comment on #10283: the count, which is at least 1; each `plan-stack` node phase,
  which is `Succeeded` unless its log holds the error of a failed check; whether the log of a
  `Succeeded` node holds the drift report and the plan; and the phase of each run since that run.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
