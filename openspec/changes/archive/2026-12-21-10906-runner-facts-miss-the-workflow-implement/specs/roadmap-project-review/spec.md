## REMOVED Requirements

### Requirement: The runner Job count reads the Jobs that start in the window
**Reason**: The implement row now creates Argo Workflow pods, not Jobs, so the old Job query misses most implement runs (#3105 closed as completed, #10906).
**Migration**: The requirement "The runner Workflow count reads the Workflow pods that start in the window" replaces it. The fact `prometheus.runner_jobs_started` selects the Workflow pods by the Workflow pod label and the repository labels in `kube_pod_labels`.

## ADDED Requirements

### Requirement: The runner Workflow count reads the Workflow pods that start in the window

The shipped fact `prometheus.runner_jobs_started` SHALL count the implement Workflows of the repository whose first pod started at or after the window start. It SHALL select the pods by the label `workflows.argoproj.io/workflow` with the value `devops-cli-implement-*` and by the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` in `kube_pod_labels`. It SHALL count each Workflow once and SHALL NOT count a Workflow that started before the window.

#### Scenario: A Workflow that started before the window and a Workflow that started in it
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_jobs_started`, filled for `example/project` and the window from `1970-01-01T01:00:00Z` to `1970-01-01T02:00:00Z`, over fixture series of `kube_pod_start_time` and `kube_pod_labels` of an implement Workflow of `example/project` with its three step pods started before the window and present in it, an implement Workflow of `example/project` with its three step pods started in the window, an implement Workflow of `other/project` started in the window, and a stage Workflow of `example/project` started in the window
- **THEN** the value is 1

#### Scenario: Only a Workflow that started before the window
- **WHEN** the fixture series hold only the implement Workflow of `example/project` that started before the window
- **THEN** the query gives no series

### Requirement: The runner pod facts read the Workflow containers

The shipped facts `prometheus.runner_memory_p90` and `prometheus.runner_cpu_max` SHALL read the containers `main`, `wait` and `gateway-proxy` of the implement Workflow pods of the repository in `kube_pod_labels`. They SHALL select the pods by the label `workflows.argoproj.io/workflow` with the value `devops-cli-implement-*` and by the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo`, and SHALL NOT read a container `runner` or `agent`.

#### Scenario: A Workflow pod of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_memory_p90` or `prometheus.runner_cpu_max` for `example/project` over a Workflow pod of `example/project` with container `main`, and a larger Workflow pod of `example/other` with container `main`
- **THEN** the value is the value of the pod of `example/project`

#### Scenario: Each Workflow container is read
- **WHEN** promtool evaluates the query of each shipped fact over one Workflow pod of `example/project` for each container `main`, `wait` and `gateway-proxy`
- **THEN** each query gives a value for the pod

#### Scenario: An old runner container is not read
- **WHEN** the fixture series hold an implement pod of `example/project` with only the container `agent`, or only the container `runner`
- **THEN** each query gives no series

### Requirement: The runner Jobs disagreement compares implement runs of the repository

The `runner_jobs` disagreement SHALL compare `prometheus.implement_runner_jobs` and `prometheus.runner_jobs_started` with tolerance `0.1`. Both facts SHALL count each implement run of the repository in the window once: one Service report or one started implement Workflow counts 1, and the three step pods of one Workflow count 1.

#### Scenario: One implement run counts 1 in both facts
- **WHEN** promtool evaluates the queries of `prometheus.implement_runner_jobs` and of `prometheus.runner_jobs_started` for `example/project` in the hour to minute 120 over one Service report of `example/project` and one implement Workflow of `example/project` with its three step pods started in the window
- **THEN** both values are 1

#### Scenario: The disagreement names the two runner facts
- **WHEN** the loader reads the shipped catalog `runner_jobs` disagreement
- **THEN** its left fact is `prometheus.implement_runner_jobs`, its right fact is `prometheus.runner_jobs_started`, and its tolerance is `0.1`
