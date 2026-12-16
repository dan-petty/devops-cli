## MODIFIED Requirements

### Requirement: The policy keeps a Job of the Service from reaching beyond its pod
The policy SHALL refuse a Job unless `app.kubernetes.io/name` on its pod template is `devops-cli-job`, a non-stage pod sets `app.kubernetes.io/component` neither to `roadmap-stage`, `project-review`, `grade-check`, `roadmap-usage-errors` nor `outcome-fit`, the pod sets `priorityClassName: batch`, the pod sets no `nodeName` or `imagePullSecrets`, the container sets no `command`, the Job sets no `manualSelector`, and `completions` and `parallelism` are 1 or unset.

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
- **WHEN** the Job from the template sets the pod label `app.kubernetes.io/component: project-review` and is not a stage Job
- **THEN** the policy refuses the Job with the pod label rule

#### Scenario: A non-stage Job with component grade-check
- **WHEN** after the release and the sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -n devops -f <job>` for a Job whose pod template sets `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: grade-check`
- **THEN** the API server refuses the Job, and the message of the pod label rule names `grade-check`

#### Scenario: A non-stage Job with component outcome-fit
- **WHEN** the Job from the template sets the pod labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit`
- **THEN** the policy refuses the Job with the pod label rule, and the message of the rule names `outcome-fit`

#### Scenario: A Job with no component label is admitted
- **WHEN** the Job from the template sets the pod label `app.kubernetes.io/name: devops-cli-job` and no `app.kubernetes.io/component` label
- **THEN** the policy admits the Job

#### Scenario: The policy manifest validates and names outcome-fit-loki-egress
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run kube-linter --hook-stage manual --all-files` run on the changed `k8s/devops/roadmap-service/admissionpolicy.yaml`
- **THEN** both commands exit 0, and the comment above the pod label rule names `outcome-fit-loki-egress` next to `grade-check-loki-egress`

#### Scenario: A live refusal of outcome-fit after the release
- **WHEN** after the release and the sync of Application `devops`, an agent runs `kubectl apply --dry-run=server --as=system:serviceaccount:devops:roadmap-service -n devops -f <job>` for a Job whose pod template sets the labels `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: outcome-fit`
- **THEN** the API server returns `Forbidden` with the message of the pod label rule, which names `outcome-fit`

#### Scenario: Stage and implement Jobs stay admitted
- **WHEN** stage and implement Jobs set `priorityClassName: batch` and valid labels
- **THEN** the policy admits each of those Jobs
