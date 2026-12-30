# Spec Delta

## REMOVED Requirements

### Requirement: No runner size table in code
**Reason**: The requirement holds only the absence of a table and a class that are gone. A table with another name passes the check.
**Migration**: None. `Service reads resources from the chosen CronJob template` holds the behavior, and `test_runner_job_keeps_template_resources_and_sets_workers_from_cpu` in `tests/roadmap/implement/test_roadmap_implement_size.py` tests it.
