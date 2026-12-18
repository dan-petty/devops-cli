## ADDED Requirements

### Requirement: A request and a limit query reads the init containers of the workload
Each request and limit query of a service dashboard SHALL read the series `kube_pod_container_resource_<kind>` and the series `kube_pod_init_container_resource_<kind>` of the resource, each with the pod matcher of the spec, combined with `or`.

#### Scenario: A table of a Job reads both families
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k running_containers` builds the dashboard of a spec of kind `Job` and reads each request and each limit query
- **THEN** each query holds `kube_pod_container_resource_<kind>` and `kube_pod_init_container_resource_<kind>` with the pod matcher of the spec, combined with `or`

### Requirement: A resource query counts only the containers that run
Each request, limit and saturation query SHALL keep only the series of a container that runs. The regular families SHALL join `kube_pod_container_status_running == 1` and the init families SHALL join `kube_pod_init_container_status_running == 1`, matched on `namespace`, `pod` and `container`.

#### Scenario: Each family joins the running state of its own container
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k running_containers` reads each request, limit and saturation query of a spec of kind `Job`
- **THEN** each `kube_pod_container_resource_<kind>` series is followed by `and on (namespace, pod, container) (kube_pod_container_status_running == 1)`, and each `kube_pod_init_container_resource_<kind>` series is followed by `and on (namespace, pod, container) (kube_pod_init_container_status_running == 1)`

### Requirement: Saturation, limit and headroom count the limits of the running containers
The saturation of each resource SHALL divide the use of each container by the limit of that container, taken from the containers that run, regular and init. The Limit line and the headroom tile of that resource SHALL read that same sum of the limits of the running containers.

#### Scenario: A runner Job pod that runs and a pod of an ended Job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py -k service-template-job` evaluates the memory saturation, the memory limit and the memory headroom query of a table of runner Jobs on a running pod with init container `agent` (23 GiB limit) and container `publish` (2 GiB limit), and on the pod of an ended Job (`publish`, 2 GiB limit, not running)
- **THEN** the saturation is 0.6956521739130435 on container `agent`, the limit is 26843545600 (25 GiB), and the headroom is 8589934592 (8 GiB)
