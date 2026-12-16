# workload-user Specification

## Purpose

The user of a project pod. A user ID above 10000 is the control that Trivy rules KSV-0020 and KSV-0021 ask for, so the pod needs no ignore entry for them.

## Requirements

### Requirement: Project workloads run as a user above 10000
The CronJobs `devops-cli`, `devops-cli-runner`, `roadmap-stage`, `repos-drift` and `openrouter-reconcile`, and the Deployment `mcp-server`, SHALL run as user ID and group ID 10001 with `fsGroup` 10001. The planner run Job and the Service Deployment SHALL keep 1000, because the admission policy requires it and the volume of the Service ignores `fsGroup`. `.trivyignore.yaml` SHALL hold an entry of KSV-0020 and KSV-0021 only for the workloads that keep 1000.

#### Scenario: The IaC scan names only the workloads that keep 1000
- **WHEN** `trivy config --ignorefile /dev/null --format json -q k8s/devops` runs on the branch
- **THEN** the report holds KSV-0020 and KSV-0021 only for `roadmap-service/cronjob-planner-run.yaml` and `roadmap-service/deployment.yaml`, and no KSV-0013

#### Scenario: The images start as user 10001
- **WHEN** `podman run --user 10001:10001 --read-only --cap-drop ALL` starts the runner, service and mcp-server images with `/tmp`, `/home/devops` and `/run/roadmap` as writable `tmpfs` volumes
- **THEN** a write to each volume, `devops --version` and `git config --global` exit 0, and `devops mcp serve` starts and serves

### Requirement: The runner image has a passwd entry for user 10001
The runner image SHALL hold a passwd entry for user ID 10001 with the home `/home/devops`, because a runner Job runs as that user and OpenSSH refuses a user ID with no passwd entry. The `runner-smoke` stage of `smoke.Dockerfile` SHALL fail without it.

#### Scenario: OpenSSH starts as user 10001
- **WHEN** the `runner-smoke` stage runs `ssh -G localhost` as user 10001 on the built runner image
- **THEN** the step exits 0, and `getent passwd 10001` gives the home `/home/devops`
