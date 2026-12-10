## ADDED Requirements

### Requirement: The stage agent bounds its test workers
The container `agent` of CronJob `roadmap-stage` SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` to the number of its CPU limit, and the admission policy `roadmap-service-jobs` SHALL refuse a stage Job whose `agent` container does not set that variable to its CPU limit.

#### Scenario: A stage agent starts no worker for each CPU of the node
- **WHEN** the stage agent runs `pytest` in a pod with a CPU limit of 1 on a node with 48 CPUs
- **THEN** `pytest-xdist` starts 1 worker
