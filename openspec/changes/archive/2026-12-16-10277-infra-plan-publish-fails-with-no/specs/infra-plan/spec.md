# Spec Delta

## ADDED Requirements

### Requirement: The infra-plan publish writes one result line

The `publish` phase of `devops roadmap step infra-plan`, and the one-run form that posts the same comment, SHALL write one `roadmap job result: job=infra_plan` line to stderr as one JSON log line inside `job_lines_to_stderr` for each comment that they post, and SHALL name the playbook in `playbook=<name>`. A phase that posts no comment and exits 0 SHALL write no result line. An exception that stops any phase SHALL write one result line with `result=failed`.

#### Scenario: The publish phase reads a plan that failed

- **WHEN** `devops roadmap step infra-plan --repo example-org/infra --pull 1 --head main --playbook ansible/playbooks/03_k3s.yaml --phase publish --work <folder>` runs on a run folder whose `out/infra-plan.json` holds a plan with the status `failed`
- **THEN** the command exits 1, and stderr holds one JSON line whose `message` starts `roadmap job result: job=infra_plan`, with `result=failed`, `success=false`, `class=infra_plan_publish` and `playbook=ansible/playbooks/03_k3s.yaml`

#### Scenario: The publish phase posts the comment

- **WHEN** the same command runs on a run folder whose plan holds a change on a host
- **THEN** the command exits 0, and stderr holds one line with `result=planned`, `success=true`, `class=none` and `playbook=ansible/playbooks/03_k3s.yaml`

#### Scenario: The one-run form posts the comment

- **WHEN** `devops roadmap step infra-plan --repo example-org/infra --pull 1 --head main` runs with no `--phase` and posts or updates the comment
- **THEN** stderr holds one line `roadmap job result: job=infra_plan` with `result=planned` or `result=failed`, and the command exits with the code that the line reports

#### Scenario: A phase that posts no comment

- **WHEN** the command runs with `--phase prepare`, with `--phase agent`, or with any phase for a repository whose `agent_access` is `none`, or with `--dry-run`
- **THEN** the command writes no `roadmap job result` line and exits 0

#### Scenario: An exception in prepare or agent

- **WHEN** the command runs with `--phase prepare` or with `--phase agent` and an exception stops the phase
- **THEN** stderr holds one line `roadmap job result: job=infra_plan` with `result=failed`, `success=false` and a non-empty `class=`, and the command exits non-zero

#### Scenario: The publish log of the next homelab Job after the release

- **WHEN** after the release an agent runs `kubectl -n devops logs <pod> -c publish` for the next `infra-plan` Job of dan-petty/homelab, or the Loki query `{namespace="devops"} |= "roadmap job result: job=infra_plan"` for the pod when the pod is gone
- **THEN** the log holds one line with `job=infra_plan repo=dan-petty/homelab`, and the line has `success=true`, or `success=false` with a non-empty `class=`

### Requirement: An infra-plan publish failure names its class

A `publish` phase that exits non-zero SHALL carry a non-empty `class=` on its result line: the class of the typed `DevOpsCLIError` that stopped the phase, as `failure_class_of` gives it, and `infra_plan_publish` when the failure has no typed class.

#### Scenario: A typed error of the publish phase

- **WHEN** `out/infra-plan.json` holds a plan of another repository and the publish phase runs
- **THEN** the command exits 1, prints the refusal on stdout, and its result line holds `result=failed`, `success=false` and `class=ci_infra`

#### Scenario: A publish phase that returns 1 with no error

- **WHEN** the publish phase reads a plan with the status `failed`, posts the comment and returns 1
- **THEN** the result line holds `result=failed`, `success=false` and `class=infra_plan_publish`, and `infra=false`
