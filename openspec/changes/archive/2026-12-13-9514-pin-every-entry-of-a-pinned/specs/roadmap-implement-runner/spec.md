# Spec Delta

## ADDED Requirements

### Requirement: The policy pins every worker count entry of the agent of a runner Job
The resources rule of the admission policy `roadmap-service-jobs` SHALL refuse a runner Job whose `agent` container holds any entry named `PYTEST_XDIST_AUTO_NUM_WORKERS` with a value other than the CPU limit of that container. The rule SHALL still require the entry.

#### Scenario: A duplicate runner worker count is refused
- **WHEN** after the release and the Argo CD sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -f .data/agent/scratch/runner-dup-xdist.yaml` *(example)* for a runner Job whose `agent` container holds `PYTEST_XDIST_AUTO_NUM_WORKERS` with the value 4 and then 64, and runs the same command on `.data/agent/scratch/runner-base.yaml` *(example)*
- **THEN** the API server refuses the duplicate Job with the message of the resources rule, and admits the base Job
