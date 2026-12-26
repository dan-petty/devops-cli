## MODIFIED Requirements

### Requirement: The runner pod facts read the Workflow containers

The shipped facts `prometheus.runner_memory_p90` and `prometheus.runner_cpu_max` SHALL read the containers `main`, `wait`, `supervisor` and `gateway-proxy` of the implement Workflow pods of the repository in `kube_pod_labels`. They SHALL select the pods by the label `workflows.argoproj.io/workflow` with the value `devops-cli-implement-*` and by the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo`, and SHALL NOT read a container `runner` or `agent`.

#### Scenario: A Workflow pod of another repository does not count
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_memory_p90` or `prometheus.runner_cpu_max` for `example/project` over a Workflow pod of `example/project` with container `main`, and a larger Workflow pod of `example/other` with container `main`
- **THEN** the value is the value of the pod of `example/project`

#### Scenario: Each Workflow container is read
- **WHEN** promtool evaluates the query of each shipped fact over one Workflow pod of `example/project` for each container `main`, `wait`, `supervisor` and `gateway-proxy`
- **THEN** each query gives a value for the pod

#### Scenario: An old runner container is not read
- **WHEN** the fixture series hold an implement pod of `example/project` with only the container `agent`, or only the container `runner`
- **THEN** each query gives no series
