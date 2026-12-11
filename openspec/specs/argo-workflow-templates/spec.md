# argo-workflow-templates Specification

## Purpose

The WorkflowTemplates of the product base `k8s/devops` run the roadmap jobs as Argo Workflows in namespace `devops`. This capability keeps each template on the release digest, and gives the no-op template of the roadmap Workflows its identity and its item mutex.

## Requirements

### Requirement: The release digest reaches each template image
The kustomization `k8s/devops/kustomization.yaml` MUST name the field `spec/templates[]/container/image` of kind `WorkflowTemplate` in a `configurations` entry. So the `images` entry of Application `devops` sets the release digest of each container template of a WorkflowTemplate, as it does for a CronJob or a Deployment.

#### Scenario: Rendered template image digest
- **WHEN** a person renders `k8s/devops` with `kubectl kustomize` with an `images` entry that sets the release digest of the service image and of the runner image
- **THEN** the image of each container template of WorkflowTemplates `devops-cli-noop`, `rag-ingest` and `infra-drift` ends with the release digest, and its pull policy is `IfNotPresent`

### Requirement: The no-op template mounts no token
WorkflowTemplate `devops-cli-noop` in namespace `devops` MUST set `automountServiceAccountToken: false` and `executor.serviceAccountName: argo-executor` in its spec. It MUST hold the mutex `item-{{workflow.parameters.repo}}-{{workflow.parameters.item}}` in the list `spec.synchronization.mutexes`, and it MUST be a resource of `k8s/devops/kustomization.yaml`.

#### Scenario: Rendered no-op template
- **WHEN** a person renders `k8s/devops` with `kubectl kustomize`
- **THEN** the render holds WorkflowTemplate `devops-cli-noop` with `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor` and the item mutex, and `argo lint --offline` accepts it

#### Scenario: Pending a person after the merge
- **WHEN** Argo CD syncs Application `devops`, and an agent runs the measurement of `k8s/README.md` with `repo=<owner>.<name>` casefolded
- **THEN** the Measurement section of `k8s/README.md` records the run date and controller version, the Workflow names and times, the 401 or 403 answer of the API server to the main container, if the mutex wait counts toward the deadline, if the wait keeps its place across a controller restart, and the template parameter behavior under `templateReferencing: Strict`

### Requirement: Artifact repository files render in the devops base
The `k8s/devops/kustomization.yaml` kustomization SHALL list `artifact-repositories.yaml` and `workflowtemplate-argo-artifacts-test.yaml` in its resources.

#### Scenario: The render holds both new objects
- **WHEN** `kubectl kustomize k8s/devops` runs on the change.
- **THEN** The command exits 0 and its output holds ConfigMap `artifact-repositories` of namespace `devops` and WorkflowTemplate `argo-artifacts-test`.

### Requirement: The devops stack applies both files after the charts
ConfigMap `artifact-repositories` and WorkflowTemplate `argo-artifacts-test` SHALL be resources of `k8s/devops/kustomization.yaml`. `devops k8s deploy-stack` SHALL apply ConfigMap `artifact-repositories` before the Helm step, because its kind is not one that a chart provides, and WorkflowTemplate `argo-artifacts-test` after the Helm step, because its kind comes from the chart `argo-workflows`.

#### Scenario: The deploy-stack dry run lists both files
- **WHEN** `uv run devops kustomize build k8s/devops` runs on the change, in a checkout with access to github.com
- **THEN** the command exits 0 and the build holds ConfigMap `artifact-repositories` and WorkflowTemplate `argo-artifacts-test`, and the kind rule of the requirement "The objects of a chart kind go after the Helm step" of `k8s-environment-root` puts the first before the Helm step and the second after it

### Requirement: The default entry names the store and the Secret
The `default` entry of ConfigMap `artifact-repositories` MUST hold the annotation `workflows.argoproj.io/default-artifact-repository: default`, bucket `argo-artifacts` at the S3 gateway Service of namespace `object-store` on port 8333, `s3ForcePathStyle: true`, `insecure: true`, `region: us-east-1`, a `keyFormat`, `archiveLogs: false`, and both keys of Secret `object-store-argo` through `accessKeySecret` and `secretKeySecret`.

#### Scenario: The render holds the endpoint, the object settings and the secret selectors
- **WHEN** `kubectl kustomize k8s/devops` runs on the change.
- **THEN** The output holds one entry under data key `default` with the default annotation, the bucket on port 8333, the path style, the region `us-east-1`, the `keyFormat`, `archiveLogs: false`, `accessKeySecret` and `secretKeySecret` with name `object-store-argo`, and no literal `accessKey` or `secretKey` value.

### Requirement: The test template passes both artifact types
WorkflowTemplate `argo-artifacts-test` SHALL declare a file output, a directory output with `archive: none`, a second step that takes both as inputs, and the `ttlStrategy` and `podGC` of `workflowtemplate-devops-cli-noop.yaml`.

#### Scenario: The render holds both artifacts and the cleanup settings
- **WHEN** `kubectl kustomize k8s/devops` runs on the change.
- **THEN** The output holds WorkflowTemplate `argo-artifacts-test` with the file output, the directory output with `archive: none`, both inputs in its second step, and the `ttlStrategy` and `podGC` fields.

### Requirement: No artifact garbage collection
Every Workflow and WorkflowTemplate of `k8s/devops` MUST leave `artifactGC` unset, and `artifact-repositories.yaml` MUST carry a comment that names the 7-day bucket lifecycle as the expiry.

#### Scenario: The render holds no artifactGC
- **WHEN** `kubectl kustomize k8s/devops` runs on the change.
- **THEN** The output holds no `artifactGC` field in a Workflow or a WorkflowTemplate.

### Requirement: The workflow pods reach the S3 gateway
NetworkPolicy `argo-workflow-egress` SHALL allow egress from the pods with the label `workflows.argoproj.io/workflow` to namespace `object-store` on TCP port 8333, and SHALL keep its rule to TCP port 6443.

#### Scenario: The render holds both rules of the policy
- **WHEN** `kubectl kustomize k8s/devops` runs on the change.
- **THEN** The output holds NetworkPolicy `argo-workflow-egress` with a namespace selector peer `kubernetes.io/metadata.name: object-store` on TCP 8333 and a peer on TCP 6443, and the new peer holds no pod selector.

### Requirement: The rendered objects pass the schema check
Each new object MUST pass the pre-commit hook `kubeconform` on the render of `k8s/devops`.

#### Scenario: kubeconform reports no invalid object
- **WHEN** `uv run pre-commit run --hook-stage manual kubeconform --all-files` runs on the change.
- **THEN** The hook exits 0 and reports no invalid or failed object for ConfigMap `artifact-repositories` and WorkflowTemplate `argo-artifacts-test`.

### Requirement: The rendered objects pass the lint check
Each new object MUST pass the pre-commit hook `kube-linter`.

#### Scenario: kube-linter reports no finding
- **WHEN** `uv run pre-commit run --hook-stage manual kube-linter --all-files` runs on the change.
- **THEN** The hook exits 0 and reports no finding for the objects of `k8s/devops`.

### Requirement: Argo lint hook checks k8s/devops Argo objects
The `.pre-commit-config.yaml` configuration SHALL define the `argo-lint` hook (`stages: [pre-push, manual]`, `files: ^k8s/devops/`, `pass_filenames: false`) running `argo lint --offline` across the `WorkflowTemplate` and `CronWorkflow` manifests of `k8s/devops` in one invocation.

#### Scenario: Hook passes on repository Argo objects
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` runs
- **THEN** it exits 0 and reports no lint error

#### Scenario: Hook fails on singular schedule key in a scratch CronWorkflow
- **WHEN** a scratch copy replaces `schedules` with `schedule` in a CronWorkflow under `k8s/devops` and `argo lint --offline` runs
- **THEN** `argo lint --offline` exits non-zero reporting the invalid singular key

### Requirement: Admission policy enforces WorkflowTemplate deadline, pod GC, and TTL
`k8s/devops/admissionpolicy-workflowtemplate.yaml` SHALL define `ValidatingAdmissionPolicy` and `ValidatingAdmissionPolicyBinding` `workflowtemplate-required-fields` using standard CEL for namespace `devops` to reject CREATE or UPDATE of a `WorkflowTemplate` lacking `spec.activeDeadlineSeconds`, `spec.podGC.strategy`, or `spec.ttlStrategy`, and SHALL be listed in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]`.

#### Scenario: Kustomize render, kubeconform, kube-linter, and deploy-stack dry run include the policy
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` and `make lint` run
- **THEN** `deploy-stack` lists `admissionpolicy-workflowtemplate.yaml` and `kubeconform` and `kube-linter` exit 0

### Requirement: Roadmap funnel WorkflowTemplate and Loki egress policy
`k8s/devops/` SHALL declare `WorkflowTemplate` `roadmap-funnel` (component `roadmap-funnel`, `activeDeadlineSeconds`, `ttlStrategy`, `podGC`, `serviceAccountName: devops-cli`, `envFrom` `devops-cli`, `since` and `repo` parameters running `devops roadmap eval funnel --since <since> --repo <repo> --json`) and `NetworkPolicy` `roadmap-funnel-loki-egress` admitting `app.kubernetes.io/component: roadmap-funnel` to namespace `logging` on TCP 3100, both listed in `k8s/devops/kustomization.yaml`.

#### Scenario: Manifest validation passes
- **WHEN** `argo-lint`, `kubeconform`, and `kube-linter` run on `k8s/devops`
- **THEN** all checks exit 0

### Requirement: Pending an agent after the deploy
After the deploy, an agent SHALL submit a Workflow from `WorkflowTemplate` `roadmap-funnel` for the earliest Monday 28-day window within Loki retention and SHALL post one comment on `#5494` with `n`, each step share and Wilson 95% interval, each staged plan's `tokens` and `cost_usd_micros`, and each cohort that has token data.

#### Scenario: Funnel Workflow completes and base comment is posted
- **WHEN** the submitted `roadmap-funnel` Workflow exits 0 and prints the JSON funnel report
- **THEN** the agent posts the Phase 0 base comment on `#5494` and a second agent verifies the numbers against the JSON output
