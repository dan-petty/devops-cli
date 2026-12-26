# Design

## Decisions
- `metrics_cmd` enters the scope in `_collect`, the function that runs once for each repository. The scope covers `install_shared_windows` and the store too, so a request of the setup counts for its repository.
- A documented query takes `last_over_time` of a series that is new in the window, and `increase` of an older one. The alert `RoadmapServiceGitHubWritesHigh` in `k8s/devops/monitoring/prometheus-rules-values.yaml` has the same form.

## Rejected alternatives
- Enter the scope in `run_metrics_sweep` of `src/devops_cli/roadmap/sweep.py`. That function gets the collector as a parameter and sends no GitHub request, and each other step command enters its scope in the command.
- Keep `increase` alone in the queries. For the pods of `roadmap-sweep` it gave 9116 requests in 3 hours, and the sum of their last values was 7200.
