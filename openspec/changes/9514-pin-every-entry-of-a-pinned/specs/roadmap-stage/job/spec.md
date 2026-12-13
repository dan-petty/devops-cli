# Spec Delta

## MODIFIED Requirements

### Requirement: The stage agent bounds its test workers
The container `agent` of CronJob `roadmap-stage` SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` to the number of its CPU limit, and the admission policy `roadmap-service-jobs` SHALL refuse a stage Job whose `agent` container holds any entry named `PYTEST_XDIST_AUTO_NUM_WORKERS` with a value other than its CPU limit.

#### Scenario: A stage agent starts no worker for each CPU of the node
- **WHEN** the stage agent runs `pytest` in a pod with a CPU limit of 1 on a node with 48 CPUs
- **THEN** `pytest-xdist` starts 1 worker

#### Scenario: A duplicate stage worker count is refused
- **WHEN** after the release and the Argo CD sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -f .data/agent/scratch/job-dup-xdist.yaml` *(example)* for a stage Job whose `agent` container holds `PYTEST_XDIST_AUTO_NUM_WORKERS` with the value 1 and then 64, and runs the same command on `.data/agent/scratch/job-base.yaml` *(example)*
- **THEN** the API server refuses the duplicate Job with the message of the resources rule, and admits the base Job

## ADDED Requirements

### Requirement: The stage rule pins every token repository entry
The stage rule of the admission policy `roadmap-service-jobs` SHALL refuse a stage Job when any entry named `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` has a value other than the repository in `c.args[3]`. The rule SHALL still require the entry.

#### Scenario: A duplicate token repository entry is refused
- **WHEN** after the release and the Argo CD sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -f .data/agent/scratch/job-dup-token.yaml` *(example)* for a stage Job with two entries named `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`, one of them the repository of `--repo` and the other another repository, and runs the same command on `.data/agent/scratch/job-base.yaml` *(example)*
- **THEN** the API server refuses the duplicate Job with the message of the stage rule, and admits the base Job
