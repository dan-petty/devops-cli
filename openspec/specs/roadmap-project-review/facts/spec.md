# roadmap-project-review/facts Specification

## Purpose
Define the shipped review catalog, its disagreements and its runner and stage facts.

## Requirements

### Requirement: The review lists the disagreements of the catalog
For each pair of facts that the catalog says must agree, the review SHALL list a disagreement when both facts are `ok` numbers and their relative difference is more than the tolerance of the pair. Each row SHALL hold the id of the pair, the two fact ids and the two values.

#### Scenario: Three disagreements
- **WHEN** fixture facts give 48.8 and 0 for the implement counters, 12 and 30 for the Service counter and kube-state-metrics, 77.22 and 118.74 for the CLI spend and the gateway spend, and 10 and 10.5 for a fourth pair with the tolerance 0.1
- **THEN** the review lists three disagreements, each with its two values, and does not list the fourth pair

### Requirement: The shipped catalog covers the review facts
The shipped `catalog.yaml` SHALL hold a fact for each SRE query Q1 to Q16 and each Kubernetes query Q2 to Q22 that the `prometheus` reader kind can read. It SHALL also hold the alert, notification, silence and Argo CD facts, the activity, release, Actions run, code-scanning and OpenSpec facts, the Service SLIs, the agentic job counters, the Renovate facts, and the gateway and CLI spend.

#### Scenario: The dry run lists the alert facts
- **WHEN** a person runs `uv run devops roadmap review run --last 7d --dry-run` in this repository
- **THEN** the output lists `ALERTS`, `alertmanager_notifications_total`, `alertmanager_silences` and `argocd_app_info` as `prometheus` facts, and the command sends 0 requests

### Requirement: The shipped catalog cites its query lists
The header of the shipped `catalog.yaml` SHALL cite the permalink of the Queries of `docs/SRE.md` at commit 6eae498088b2ff86a06883638e50b1a4fe3ad11a (SRE Q1 to Q16) and of `docs/K8S_PERFORMANCE.md` of PR #5492 at commit d0f6e42d117badb5f5b68d47eb25a74e33f01609 (Kubernetes Q2 to Q22).

#### Scenario: The header names both query lists
- **WHEN** a person reads the comment lines at the top of `catalog.yaml`
- **THEN** they hold both permalinks

### Requirement: The shipped catalog holds no usage-error row
The shipped `catalog.yaml` SHALL hold no fact on `devops_cli_usage_error_total`, because that counter has 0 series, and no LogQL fact of the CLI usage errors, which #4840 adds.

#### Scenario: The dry run lists no usage-error fact
- **WHEN** a person runs `uv run devops roadmap review run --last 7d --dry-run` in this repository
- **THEN** the output holds no `devops_cli_usage_error_total` and no `cli_usage_error`

### Requirement: The stage SLI counts the outcomes of the stage items
The shipped fact `prometheus.stage_sli` SHALL be the share of the stage items of the repository of the review that ended `staged` or `needs_split`, over the items of `devops_cli_roadmap_stage_total` that ended with a result other than `skipped`. It SHALL be 0 when no item ended well, and have no value when no item ended. Its definition SHALL name the owner decision of 2026-11-21 on #4692.

#### Scenario: Good and bad outcomes of one repository
- **WHEN** promtool evaluates the query of the shipped `prometheus.stage_sli`, filled for `example/project` and a window of 1 hour, over fixture series that add 6 `staged`, 2 `needs_split`, 1 `failed`, 1 `degenerate` and 5 `skipped` items of `example/project` and 10 `failed` items of `example/other` in the window
- **THEN** the value is 0.8

#### Scenario: Only bad outcomes
- **WHEN** the fixture series add only 3 `failed` items of `example/project`
- **THEN** the value is 0

#### Scenario: Only skipped items
- **WHEN** the fixture series add only 5 `skipped` items of `example/project`
- **THEN** the query gives no series

### Requirement: No spend disagreement pair
The project review catalog SHALL define no disagreement pair named `spend`.

#### Scenario: Shipped catalog omits the spend pair
- **WHEN** `load_catalog()` reads `src/devops_cli/roadmap/project_review/catalog.yaml`
- **THEN** no entry in `catalog.disagreements` has `id == "spend"`

### Requirement: Both spend facts stay separate
The project review catalog MUST keep `prometheus.cli_spend` and `prometheus.gateway_spend` as separate facts.

#### Scenario: Dry run lists both spend facts
- **WHEN** a person runs `uv run devops roadmap review run --since 2026-11-16T12:00Z --until 2026-11-17T12:00Z --dry-run`
- **THEN** the command exits 0 and prints a line for `prometheus.cli_spend` and a line for `prometheus.gateway_spend`

### Requirement: The listing gives the issue lead time at the 50th and 85th percentiles by nearest rank
The shipped review catalog SHALL define `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85` on the shared `repos/{repo}/issues?state=all` listing read, computing the nearest-rank 50th and 85th percentiles in hours over issues closed as `completed` inside the window and leaving out pull requests, `not_planned` closes, and closes outside the window.

#### Scenario: Twenty completed issues and excluded records
- **WHEN** the `jq` value and `n` programs of `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85` run over 20 completed issues with lead times of 1 h to 20 h plus one `not_planned` close, one pull request, and one issue closed before the window
- **THEN** p50 is 10, p85 is 17, and `n` is 20 for each fact

#### Scenario: Empty window gives no value
- **WHEN** the `jq` value programs run over a listing with no completed issue closed in the window
- **THEN** each value program gives `empty` rather than 0, and `n` is 0

### Requirement: The runner Workflow count reads the Workflow pods that start in the window

The shipped fact `prometheus.runner_jobs_started` SHALL count the implement Workflows of the repository whose first pod started at or after the window start. It SHALL select the pods by the label `workflows.argoproj.io/workflow` with the value `devops-cli-implement-*` and by the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` in `kube_pod_labels`. It SHALL count each Workflow once and SHALL NOT count a Workflow that started before the window.

#### Scenario: A Workflow that started before the window and a Workflow that started in it
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_jobs_started`, filled for `example/project` and the window from `1970-01-01T01:00:00Z` to `1970-01-01T02:00:00Z`, over fixture series of `kube_pod_start_time` and `kube_pod_labels` of an implement Workflow of `example/project` with its three step pods started before the window and present in it, an implement Workflow of `example/project` with its three step pods started in the window, an implement Workflow of `other/project` started in the window, and a stage Workflow of `example/project` started in the window
- **THEN** the value is 1

#### Scenario: Only a Workflow that started before the window
- **WHEN** the fixture series hold only the implement Workflow of `example/project` that started before the window
- **THEN** the query gives no series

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

### Requirement: The runner Jobs disagreement compares implement runs of the repository

The `runner_jobs` disagreement SHALL compare `prometheus.implement_runner_jobs` and `prometheus.runner_jobs_started` with tolerance `0.1`. Both facts SHALL count each implement run of the repository in the window once: one Service report or one started implement Workflow counts 1, and the three step pods of one Workflow count 1.

#### Scenario: One implement run counts 1 in both facts
- **WHEN** promtool evaluates the queries of `prometheus.implement_runner_jobs` and of `prometheus.runner_jobs_started` for `example/project` in the hour to minute 120 over one Service report of `example/project` and one implement Workflow of `example/project` with its three step pods started in the window
- **THEN** both values are 1

#### Scenario: The disagreement names the two runner facts
- **WHEN** the loader reads the shipped catalog `runner_jobs` disagreement
- **THEN** its left fact is `prometheus.implement_runner_jobs`, its right fact is `prometheus.runner_jobs_started`, and its tolerance is `0.1`

### Requirement: The CPU throttling fact counts a pod under gVisor
For the pods whose CPU periods the kernel counts on the series of the pod only, the shipped fact `prometheus.cpu_throttling` SHALL give one row for each value of the label `app.kubernetes.io/component`, or the name of the pod when it has none, in the label `workload`. A pod whose containers count periods SHALL have its rows by container name only. The base of the fact SHALL read the series of the pods and of the containers.

#### Scenario: A pod under gVisor has one row
- **WHEN** a pod has 100 periods in a minute with 40 throttled on the series of the pod, the counters of its containers stay at 4, and the pod has no component label
- **THEN** the fact has one row with the name of the pod and the ratio 0.4

#### Scenario: The pods of one component have one row
- **WHEN** two such pods have the component `roadmap-stage`, with 40 and 60 throttled of 100 periods in a minute, and the labels of one pod change in the window
- **THEN** the fact has one row with the workload `roadmap-stage` and the ratio 0.5

#### Scenario: A pod whose containers count periods has no row of the pod
- **WHEN** two containers of a pod are throttled in 45 % and 30 % of their periods, and the series of the pod holds the sum of both
- **THEN** the fact has one row for each container and no other row

#### Scenario: One component with and without gVisor
- **WHEN** one pod of the component `api` counts its periods on its containers, and a second pod of it runs under gVisor and is throttled in 60 % of its periods
- **THEN** the row of the workload `api` has the ratio 0.6

#### Scenario: A container with one sample in the window
- **WHEN** the counter of the container of a short job has one sample of 900 periods, and the series of its pod has an increase
- **THEN** the fact has no row for the pod
