# Proposal

## Why

The warning alert `GitHubSettingsDriftFailed` fires when a run of WorkflowTemplate
`github-settings-drift` ends in the phase `Failed` (#10283). A run also ends `Failed` when the
drift check found drift, because `devops tf drift` and `devops tf plan -detailed-exitcode` exit
`2` on drift and step `plan-stack` gives that code back
(`k8s/devops/workflowtemplate-github-settings-drift.yaml:143-150`). The alert therefore fires for
a normal result of the check, and it cannot tell drift from a broken check.

## What Changes

- New command `devops tf drift-stack <directory>`. It runs the read-only drift report and the
  detailed plan of one stack, prints both of them, exits `0` when the check ran, with drift or
  with no drift, and exits `1` when the check failed.
- Step `plan-stack` of `k8s/devops/workflowtemplate-github-settings-drift.yaml` runs
  `devops tf drift-stack` and holds no exit-code branch. A run with drift ends `Succeeded`. A run
  ends `Failed` only when the check failed or step `resolve-stacks` failed. The nested timeouts
  keep their order: 900 s init plus 1200 s check below the step timeout of 2400 s, below
  `activeDeadlineSeconds` 3600.
- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the `summary` and the `description` of
  `GitHubSettingsDriftFailed` name a failed check and no longer say that the alert fires when the
  check found drift. The expression stays as it is.
- `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`: the expected annotations of the
  two `GitHubSettingsDriftFailed` cases follow the new text, the `Succeeded` case names a run
  that found drift or no drift, and one case proves that a `Failed` run older than one hour stays
  quiet.
- `k8s/README.md`: the row of `GitHubSettingsDriftFailed` states that a run with drift ends
  `Succeeded` and that the alert fires only when the check failed or no stack resolved.
- Delete the exit-code branch of step `plan-stack`
  (`k8s/devops/workflowtemplate-github-settings-drift.yaml:143-150`).
- The change carries a spec delta: it adds a command and changes a manifest that a person and
  the alert table observe. It fits one pull request.

## Capabilities

- Modified Capabilities: `github-settings-drift` (`openspec/specs/github-settings-drift/spec.md`).
  Two requirements are added, and the scenario of two existing requirements follows the new exit
  codes. No new capability.

## Impact

- `src/devops_cli/commands/tf.py`, `src/devops_cli/lang/en/help.py`,
  `src/devops_cli/lang/en/messages.py` and the generated `docs/commands/tf.md`.
- `tests/k8s/test_github_settings_drift.py`.
- `k8s/devops/workflowtemplate-github-settings-drift.yaml`,
  `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/README.md` and
  `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.
- The exit codes of `devops tf drift` and `devops tf plan` stay the same for each other caller.

## Feasibility

The premise holds, and the probe lines of the plan run show it:

- `devops tf drift` exits `2` on drift (`src/devops_cli/tf/analysis.py:583-597`,
  `openspec/specs/tf-drift/spec.md:29`).
- `devops tf plan` keeps the exit code of its `tofu` child (`src/devops_cli/tf/analysis.py:69-83`).
  `uv run pytest -q tests/commands/test_tf.py -k "detailed_exit_code or exits_two"` printed
  `3 passed`, also the case that a `tofu plan -detailed-exitcode` child with exit code `2` makes
  the command exit `2` (`tests/commands/test_tf.py:194-205`).
- Step `plan-stack` gives that code back: a copy of lines 143-150 of the manifest, with children
  that exit `2`, exits `2`.
- Argo marks a node `Failed` for that code: `openspec/specs/github-settings-drift/spec.md:58`
  records a live `plan-stack` node that ended `Failed` with `main: Error (exit code 2)`, and
  `openspec/changes/archive/2026-12-10-9284-settings-drift-guard/tasks.md` records that the node
  ends `Failed` only when the log shows a real plan diff. The alert reads that phase
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:776-781`).

Two acceptance criteria of the issue need a note:

- The criterion names `promtool test rules tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.
  That command fails as written: the fixture names `argo_workflows.rules.yaml`
  (`tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:7`), which the folder does not hold,
  so `promtool` printed `WARNING: no file match pattern
  tests/fixtures/prometheus_rules/argo_workflows.rules.yaml` and `FAILED`. The repository runs the
  same fixture through `uv run pytest -q tests/prometheus/test_k8s_monitoring_alerting.py -k
  promtool_accepts_every_alert_rule`, which writes the rule group next to a copy of the fixture and
  runs `promtool test rules` (`tests/prometheus/test_k8s_monitoring_alerting.py:771-801`). The
  change uses that command and writes no rendered rule file into the fixture folder.
- The criteria name `uv run pytest tests/k8s/test_github_settings_drift.py` for the exit codes of
  the WorkflowTemplate. The repository rule (`openspec/config.yaml:30`) forbids a scenario of a
  manifest as the proof of a test that reads the file. The change therefore moves the exit-code
  decision into `devops tf drift-stack`, the one command that step `plan-stack` runs, so the test
  asserts the exit code of that code, and `argo-lint` and `uv run devops k8s lint k8s/devops`
  prove the manifest.

## Existing Tool Considered

snyk/driftctl (Apache-2.0, maintained) is the tool that the alternatives check of #10283 names,
with the verdict `partly`. It reads Terraform state only: it has no OpenTofu state, no schedule,
no Argo Workflow and no correction of the settings. The runner image holds no `driftctl`; the
command `grep -rn driftctl Dockerfile k8s/ src/ | wc -l` gives `0`. A second drift tool in the
runner image would have to cover the GitHub and Kubernetes state backends of the stacks, the
ignore rule of the `etag` and `vulnerability_alerts` noise (#9748) and the Argo integration,
which is more work to build, keep and fix than the command that this change adds: about 60 lines
of Python in `src/devops_cli/commands/tf.py`, one help text, one message and three tests.

Internal code that the change deletes: the exit-code branch of step `plan-stack`
(`k8s/devops/workflowtemplate-github-settings-drift.yaml:143-150`).
