# Proposal: A drift of the GitHub settings fires an alert

## Why

CronWorkflow `github-settings-drift` compares each OpenTofu root of the GitHub settings with GitHub every night. A difference ends the run `Succeeded` (#10924), and only the log of the pod shows it. #10924 left the alert out because `RepositorySettingsDrift` reported the same settings from `devops repos onboard`. #7497 deletes those rows, because the roots hold the settings (ADR 0041). Then nobody learns that a person changed a setting in the GitHub UI, for example a required check of `main` (#11630).

## What Changes

- `devops tf drift` sets the gauge `devops_cli_tf_drift_changes` with the labels `repo` and `stack` to the number of changes that it counts, zero included. It sets the gauge only for a root that `tf.stacks` names, and it sets nothing when the check fails.
- The alert `GitHubSettingsDrift` fires for each root whose last nightly value is above zero, and it names the root.
- The template gives the drift command one `service.instance.id` for each root, so the value of a later run replaces the earlier one and ends the alert.

## Capabilities

### Modified Capabilities

- `github-settings-drift`: a drift finding fires an alert that names the root.

## Impact

`src/devops_cli/commands/tf.py`, `src/devops_cli/tf/access.py`, one instrument, `k8s/devops/workflowtemplate-github-settings-drift.yaml` and the rule group `repos-drift`. The exit codes and the output of `devops tf drift` do not change. The first nightly run after the release fires the alert when a root has a drift that day.

## Existing Tool Considered

Argo Workflows can send a metric of its own from a template (`metrics.prometheus`). The value would live in the memory of the controller, and a restart of the controller would end the alert with no new check. `devops repos onboard --all --plan` and `devops infra drift` already send a gauge over OTLP, and the alert group `repos-drift` reads one in the same way. The change adds no dependency.
