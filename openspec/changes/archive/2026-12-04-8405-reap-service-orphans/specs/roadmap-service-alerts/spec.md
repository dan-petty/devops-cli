## ADDED Requirements

### Requirement: The process alert warns before the pod limit
The rule group `roadmap-service` SHALL hold the warning alert `DevopsPodProcessesNearLimit`. It SHALL fire when the tasks of a pod in namespace `devops` stay above 50% of the process limit of that pod for 15 minutes. It SHALL read the pod cgroup series of `container_threads` and `container_threads_max`, and SHALL not count a pod whose limit is 0.

#### Scenario: The tasks stay above half of the limit
- **WHEN** `promtool test rules` evaluates a pod that holds 3072 of its 4096 tasks from the 6th minute
- **THEN** `DevopsPodProcessesNearLimit` fires with the namespace and the pod at the 25th minute, and it does not fire at the 12th or the 20th minute

#### Scenario: A container series, a pause series, a pod below half, a pod with no limit, or another namespace
- **WHEN** `promtool test rules` evaluates a container series or a pause container series near the limit, a pod cgroup at 45% of its limit, a pod cgroup with a limit of 0, or a pod of another namespace
- **THEN** no alert fires for it

## MODIFIED Requirements

### Requirement: Each selector names the Service

Each selector of a `devops_cli_` series in the group SHALL have `job="roadmap-service"`, and each kube-state-metrics selector SHALL have `namespace="devops"` and the deployment `roadmap-service` or its pods. Each selected series SHALL be one that the code of the Service exports, that the kube-state-metrics of the cluster keeps, or that cAdvisor of the kubelet gives for a pod of namespace `devops`. Only `DevopsPodProcessesNearLimit` selects each pod of the namespace.

#### Scenario: The selectors of the group

- **WHEN** a test reads the selectors of the group
- **THEN** each `devops_cli_` selector has `job="roadmap-service"`, each `kube_` selector has `namespace="devops"` and `deployment="roadmap-service"` or `pod=~"roadmap-service-.+"`, and each `container_` selector has `namespace="devops"`

#### Scenario: A workstation's series

- **WHEN** `promtool test rules` evaluates the same series with `job="devops-cli"` or `job="kubernetes-pods"`
- **THEN** no alert of the group counts it
