## MODIFIED Requirements

### Requirement: A runner fact selects the Jobs or pods of the repository by their labels

Each runner fact SHALL join `kube_job_labels` or `kube_pod_labels` on `{owner_label}` and `{repo_label}`, and SHALL name no fixed namespace. A Job fact SHALL give `not_before` `2026-12-03T18:19:00Z`, and a pod fact SHALL give `not_before` `2026-12-08T22:50:00Z`: the first times of the label series.

#### Scenario: A Job of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_jobs_slo2` for `example/project` over a slow review Job and a fast fix-checks Job of `example/project`, and a fast fix-checks Job of `example/other`
- **THEN** the value is 0.5

#### Scenario: A pod of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_memory_p90` or `prometheus.runner_cpu_max` for `example/project` over an implement Workflow pod of `example/project` with container `main` and a larger implement Workflow pod of `example/other` with container `main`
- **THEN** the value is the value of the pod of `example/project`

#### Scenario: Each shipped runner fact holds the label placeholders
- **WHEN** a test reads each shipped fact whose query names `kube_job_status_*`, `kube_pod_start_time` or the Workflow pod label and holds no `{namespaces}`
- **THEN** each such query holds `{owner_label}` and `{repo_label}`, and the runner facts are `prometheus.runner_jobs_slo2`, `prometheus.runner_jobs_started`, `prometheus.runner_memory_p90` and `prometheus.runner_cpu_max`
