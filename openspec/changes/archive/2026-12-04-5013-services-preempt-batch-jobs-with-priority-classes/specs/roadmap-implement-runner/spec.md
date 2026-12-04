## MODIFIED Requirements

### Requirement: The policy keeps a Job of the Service from reaching beyond its pod
The policy SHALL refuse a Job unless `app.kubernetes.io/name` on its pod template is `devops-cli-job`, a non-stage pod sets `app.kubernetes.io/component` neither to `roadmap-stage` nor to `project-review`, the pod sets `priorityClassName: batch`, the pod sets no `nodeName` or `imagePullSecrets`, the container sets no `command`, the Job sets no `manualSelector`, and `completions` and `parallelism` are 1 or unset.

#### Scenario: A pod with the label of the Service
- **WHEN** the Job from the template changes the label `app.kubernetes.io/name` of its pod to `roadmap-service`, to the name of another pod, or removes the labels
- **THEN** the policy refuses the Job and names the rule

#### Scenario: A Job that reaches beyond the pod
- **WHEN** the Job from the template changes in one way: missing or non-`batch` `priorityClassName`, a `nodeName`, an `imagePullSecrets` entry, a container `command`, `manualSelector`, 2 for `completions`, or 2 for `parallelism`
- **THEN** the policy refuses the Job and names the rule

#### Scenario: The default values
- **WHEN** the Job from the template names `priorityClassName: batch`, `completions: 1`, `parallelism: 1` and `manualSelector: false`
- **THEN** the policy admits the Job

#### Scenario: A non-stage Job with component project-review
- **WHEN** `tests/k8s/test_k8s_priority_classes.py` checks a non-stage Job rule where pod label `app.kubernetes.io/component` is `project-review`
- **THEN** the policy expression refuses the Job with the pod label rule

#### Scenario: Stage and implement Jobs stay admitted
- **WHEN** stage and implement Jobs set `priorityClassName: batch` and valid labels
- **THEN** the policy admits each of those Jobs

## ADDED Requirements

### Requirement: Priority classes in k8s/devops
The repository SHALL define `PriorityClass` manifests `platform`, `service`, and `batch` in `k8s/devops/priorityclasses.yaml` ordered `platform` > `service` > `0` > `batch` with `preemptionPolicy: Never` on `batch`, set `priorityClassName: service` on Deployment `roadmap-service`, set `priorityClassName: batch` on CronJobs `devops-cli-runner`, `roadmap-stage`, and `devops-cli-planner-run`, and set `podPriorityClassName: batch` on WorkflowTemplate `rag-ingest`.

#### Scenario: Kustomize build passes schemas and priority invariants
- **WHEN** `kubectl kustomize k8s/devops` is validated with `kubeconform`, `devops k8s lint k8s/devops`, and `tests/k8s/test_k8s_priority_classes.py`
- **THEN** all checks exit `0`
