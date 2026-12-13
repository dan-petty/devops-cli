## RENAMED Requirements

- FROM: `### Requirement: A refused identity and a throttle are critical`
- TO: `### Requirement: A refused identity is critical and a low GitHub budget warns`

## MODIFIED Requirements

### Requirement: The roadmap Service has its own alert group

The rule group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the critical alert `RoadmapServiceIdentityRefused` and the warning alerts `RoadmapServiceGitHubThrottled`, `RoadmapServiceJobsFailing`, `RoadmapServiceLaneStalled`, `RoadmapServiceRestarted`, `RoadmapServiceUnavailable`, `RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceModelRequestsHigh`, and promtool SHALL accept them.

#### Scenario: promtool reads the rules

- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** it accepts each expression and each annotation template, and the throttle alert holds the severity `warning`

### Requirement: Each selector names the Service

Each selector of a `devops_cli_` series in the group SHALL have `job="roadmap-service"`, and `RoadmapServiceGitHubThrottled` SHALL also select `job="roadmap-stage"`. Each kube-state-metrics selector SHALL have `namespace="devops"` and the deployment `roadmap-service` or its pods. Each selected series SHALL be one that the Service exports, that kube-state-metrics keeps, or that cAdvisor gives for a pod of namespace `devops`. Only `DevopsPodProcessesNearLimit` selects each pod of the namespace.

#### Scenario: The selectors of the group

- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-service"` or, for `RoadmapServiceGitHubThrottled`, `job=~"roadmap-service|roadmap-stage"`, each `kube_` selector uses `namespace="devops"` and `deployment="roadmap-service"` or `pod=~"roadmap-service-.+"`, and each `container_` selector uses `namespace="devops"`

#### Scenario: A workstation's series

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the same series under `job="devops-cli"` or `job="kubernetes-pods"`
- **THEN** no alert of the group counts it, and a `devops_cli_` selector names only a series that the Service exports, the kube-state-metrics keeps, or cAdvisor gives for a pod of namespace `devops`

### Requirement: A refused identity is critical and a low GitHub budget warns

`RoadmapServiceIdentityRefused` SHALL fire with critical severity while the refusal counter of the Service is above 0. `RoadmapServiceGitHubThrottled` SHALL fire with warning severity after 10 minutes while the remaining GitHub budget of the resources `core` and `graphql` is under 0.1, and it SHALL NOT fire on a throttle wait. It SHALL read each budget gauge with `last_over_time` over 30 minutes, so that samples that are more than 5 minutes apart still hold the condition for the 10 minutes.

#### Scenario: A refused identity

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a refusal counter of the Service at 1
- **THEN** `RoadmapServiceIdentityRefused` fires with the identity and the severity `critical`, and holds while the counter stays at 1

#### Scenario: One throttle

- **WHEN** the promtool case holds one throttle wait sample of 2 s for `core` while the remaining budget ratio is 0.5
- **THEN** `RoadmapServiceGitHubThrottled` stays quiet

#### Scenario: A core budget of 0.05

- **WHEN** the promtool case holds a `core` budget of 250 of 5,000 for the Service, beside a `code_search` budget at its normal low of 0.1
- **THEN** `RoadmapServiceGitHubThrottled` is quiet at the 9th minute and fires at the 10th minute with the job, the resource `core` and the severity `warning`

#### Scenario: A low budget of a stage Job

- **WHEN** the promtool case holds a `graphql` budget under 0.1 for the job `roadmap-stage`
- **THEN** `RoadmapServiceGitHubThrottled` fires with the job `roadmap-stage`

#### Scenario: Samples 15 minutes apart

- **WHEN** the promtool case holds a `core` budget of 250 of 5,000 for the Service with one sample each 15 minutes
- **THEN** `RoadmapServiceGitHubThrottled` is quiet at the 9th minute, fires at the 10th minute and still fires at the 40th minute with the severity `warning`
