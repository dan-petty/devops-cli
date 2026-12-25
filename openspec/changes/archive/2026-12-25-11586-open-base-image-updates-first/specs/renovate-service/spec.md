## ADDED Requirements

### Requirement: The update of a base image goes first
In `.github/renovate.json`, the rule of the images of the root `Dockerfile` and the group rule of each base image SHALL set the same `prPriority` above 0. No other rule SHALL set `prPriority`. Renovate opens at most 2 pull requests in one run, and it sorts by `prPriority` before the update type and the title.

#### Scenario: The rules of the base images hold the priority
- **WHEN** `tests/invariants/test_workflow_contracts.py::test_renovate_opens_the_updates_of_the_base_images_first` reads the images of the root `Dockerfile` and the `packageRules`
- **THEN** each image has a group rule with `prPriority` above 0, and no other rule sets one

#### Scenario: Pending an agent after the merge
- **WHEN** an agent reads the Dependency Dashboard issue after the next 2 runs of CronJob `renovate`
- **THEN** the section "Rate-Limited" does not list `renovate/devtools` or `renovate/uv`
