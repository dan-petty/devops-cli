## MODIFIED Requirements

### Requirement: The parallel limit is a setting
The Service SHALL read the setting `roadmap.implement.max_parallel_jobs` as a whole number of at least 1. It SHALL use 1 when the configuration holds no value. The setting SHALL have the default 1 and the variable `DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS`. The limit SHALL count the Workflows and the Jobs of one repository only.

#### Scenario: Default limit
- **WHEN** the configuration holds no value for the parallel limit setting
- **THEN** the implement round reports a limit of 1 and creates at most one implement Job

#### Scenario: A limit of two
- **WHEN** the setting is 2 and two eligible items of one repository have disjoint change file sets
- **THEN** the round creates two implement Jobs

#### Scenario: Two repositories with a limit of one
- **WHEN** the test `test_two_repositories_run_one_implement_workflow_each_at_one_time` in `tests/roadmap/implement/test_roadmap_implement_submit.py` runs two rounds for each of two repositories, each with two due items and disjoint plans, and the setting is 1
- **THEN** the cluster holds one implement Workflow for each repository, and the two have different names, repository labels and lock parameters
