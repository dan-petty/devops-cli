# Design

## Context

See `proposal.md` - Why. Two facts shape the change:

- `_target` in `src/devops_cli/commands/roadmap_shared.py:63-71` is the only repository resolution of the `roadmap brain` group. It reads `--repo`, else the origin of a checkout, and prints `Cannot resolve the repository; pass --repo owner/name.` when neither names a repository. Five commands of the group call it (`src/devops_cli/commands/roadmap_brain.py:71`, `:324`, `:352`, `:378` and the daily helper).
- The rule that the issue asks to reuse exists: `incident_repository(repo)` returns `repo`, else the first repository of `service.repos`, else None (`src/devops_cli/roadmap/steps/incident.py:81-87`), and `devops roadmap step incident` turns None into exit 1 with a message that names both sources (`src/devops_cli/commands/roadmap_step_incident.py:53-56`).

## Goals / Non-Goals

Goals:

- A scheduled run of `brain-weekly` in a pod with no checkout takes the first repository of `service.repos`.
- `--repo` still wins, and a local checkout keeps its behavior.
- A run that resolves no repository exits 1 and names `--repo` and `service.repos`.

Non-Goals:

- `brain aggregate` and `brain improve`, and the `repair`, `consolidate`, `evaluate` and `daily` subcommands. The issue names the weekly run only, and those commands keep the message that their tests assert (`tests/commands/test_roadmap_brain.py:172-180`).
- A repository name in the WorkflowTemplate or the CronWorkflow. The issue states that the template stays as it is, and a name in the manifest would pin one repository in a setting that is the Service's (`docs/CONFIGURATION.md`, `service.repos`).

## Decisions

### 1. `_target` gains a keyword that takes the first repository of `service.repos`

`_target(repo, folder=None, *, setting: bool = False)` resolves `repo or get_repo_origin_name(find_repo_root(folder or Path.cwd()))` as today. When that is empty and `setting` is true, it takes `incident_repository(None)` and reuses the rule of the incident step. When the result is empty or holds no `/`, it prints `Cannot resolve the repository; pass --repo owner/name or set service.repos.` and exits 1 when `setting` is true, and keeps the message of `roadmap_shared.py:68` otherwise. `brain_weekly_cmd` calls `_target(repo, setting=True)` (`src/devops_cli/commands/roadmap_brain.py:324`).

This keeps the checkout read in one function (`AGENTS.md` rule 11) and keeps the message of the other four commands as their tests assert it. The keyword is off by default, so no other caller changes.

Rejected: a second resolver in `roadmap_brain.py` that reads `get_repo_origin_name(find_repo_root(...))` itself. That copies the checkout rule of `roadmap_shared.py:66` into a second place, and the two can drift.

Rejected: give every `roadmap brain` subcommand the `service.repos` fallback. The issue names the weekly run, and the existing test of the other three (`tests/commands/test_roadmap_brain.py:172`) asserts the checkout-only resolution. A later issue can widen it.

### 2. The order is `--repo`, then the checkout, then `service.repos`

A run on a workstation keeps the origin of its checkout, which is the behavior of the command today; only a run with no checkout, such as the pod, reads the setting. `repo` is truthy before any later branch, so an explicit `--repo` wins over the setting and over a checkout.

Rejected: `service.repos` before the checkout. That changes the repository that a local run of `devops roadmap brain weekly` in a second checkout uses, which the pod failure does not need.

Rejected: pass `--repo` in `k8s/devops/workflowtemplate-roadmap-brain-weekly.yaml`. The issue states that the template stays as it is, and the setting `service.repos` is the repository list of the Service.

### 3. The post-release run is a check after the merge, not part of the code

The fourth acceptance criterion needs a cluster run of `brain-weekly`, which the implement agent cannot reach. The code change is provable offline: the probe in `proposal.md` - Feasibility reproduces the failure in a folder with no checkout. The cluster check is a plain bullet under `## Workflow follow-up` of `tasks.md`, with the command and the result that the review agent posts on the issue.

## Rejected alternatives

- **A second resolver in `roadmap_brain.py`.** It copies the checkout rule of `src/devops_cli/commands/roadmap_shared.py:66` (`get_repo_origin_name(find_repo_root(folder or Path.cwd()))`) into a second function, so the two can drift.
- **`service.repos` before the checkout.** It changes the repository of a local run in a checkout, which no acceptance criterion of the issue asks for; the issue names the pod run only.
- **`--repo` in the WorkflowTemplate.** The issue states that the template stays as it is, and `src/devops_cli/commands/roadmap_brain.py:324` resolves the repository of a run with no checkout once the change is in place.
- **The fallback for every `roadmap brain` subcommand.** `tests/commands/test_roadmap_brain.py:172-180` asserts the checkout-only resolution of `repair`, `consolidate` and `evaluate`, and the issue names `brain weekly` only.
