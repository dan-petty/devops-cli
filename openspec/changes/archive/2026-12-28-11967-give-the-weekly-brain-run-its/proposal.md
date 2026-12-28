# Proposal

## Why

The first scheduled run of CronWorkflow `brain-weekly` ended `Failed` after 4 seconds with `✗ Cannot resolve the repository; pass --repo owner/name.`, and every later run fails the same way (#11967). The WorkflowTemplate passes no `--repo`, so the pod must take its repository from the configured `service.repos`, as the incident step does.

## What Changes

- `devops roadmap brain weekly` resolves its repository from `--repo`, then from the origin of a git checkout in the working folder, then from the first repository of `service.repos` through `incident_repository` of the incident step (#11967).
- When none of the three names a repository, the command exits 1 with a message that names `--repo` and `service.repos`.
- `k8s/devops/workflowtemplate-roadmap-brain-weekly.yaml` and `k8s/devops/cronworkflow-brain-weekly.yaml` stay as they are: the template names no repository.
- No other `roadmap brain` subcommand changes. `repair`, `consolidate` and `evaluate` keep their error text and their checkout-only resolution.

The change carries a spec delta because the repository resolution error message and the repository that the command uses are observable by a consumer of `devops roadmap brain weekly`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/upkeep`: the weekly run `brain-weekly` gains the repository resolution of the incident step, and its missing-repository error names `service.repos`.

## Impact

- `src/devops_cli/commands/roadmap_shared.py`: `_target` gains a keyword that takes the first repository of `service.repos` and names the setting in its error.
- `src/devops_cli/commands/roadmap_brain.py`: `brain_weekly_cmd` passes that keyword.
- `src/devops_cli/roadmap/steps/incident.py`: unchanged; `incident_repository` is reused.
- `tests/commands/test_roadmap_brain.py`: three tests of the weekly command.
- `tests/roadmap/test_brain_weekly.py`: the `_target` stub of one existing test accepts the new keyword.
- No manifest, no dependency and no setting changes.

The change fits one pull request.

## Feasibility

Confirmed on release 0.450.4 at commit `972c4c716`. The CronWorkflow `brain-weekly` runs `30 22 * * 0` UTC (`k8s/devops/cronworkflow-brain-weekly.yaml:15`) and the template runs `devops roadmap brain weekly --confirm --skip-if-paused` with no `--repo` (`k8s/devops/workflowtemplate-roadmap-brain-weekly.yaml:66-71`). `brain_weekly_cmd` calls `_target(repo)` (`src/devops_cli/commands/roadmap_brain.py:324`), and `_target` reads only `--repo` and the origin of a checkout (`src/devops_cli/commands/roadmap_shared.py:63-69`). A probe in a folder that is no checkout, with `DEVOPS_CLI_SERVICE_REPOS='["example/one","example/two"]'`, printed `✗ Cannot resolve the repository; pass --repo owner/name.` and exited 1, so the pod failure reproduces offline. The rule to reuse is in place: `incident_repository` returns `repo`, else the first repository of `service.repos` (`src/devops_cli/roadmap/steps/incident.py:81-87`), and `devops roadmap step incident` exits 1 with `Cannot resolve the repository; pass --repo owner/name or set service.repos.` (`src/devops_cli/commands/roadmap_step_incident.py:53-56`). The cluster run of the last acceptance criterion is a check after the release, not a prerequisite of the code change.

**Premise verdict:** holds

## Existing Tool Considered

None covers this need. The alternatives check of 2026-12-27 in the issue body records verdict `none` and names no tool; the change edits 2 project files and reuses the project's own `incident_repository`. Written cost of the own code: about 1,000 tokens to build (2 short edits and 3 tests), about 500 tokens to keep and fix, and about 30 minutes elapsed.

The change deletes no internal code.
