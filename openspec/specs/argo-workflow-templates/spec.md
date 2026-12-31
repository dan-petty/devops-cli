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
WorkflowTemplate `devops-cli-noop` in namespace `devops` MUST set `automountServiceAccountToken: false` and `executor.serviceAccountName: argo-executor` in its spec. It MUST hold the mutex `item-{{workflow.parameters.repo}}-shard-{{=asInt(workflow.parameters.item) % 16}}` in the list `spec.synchronization.mutexes`, and it MUST be a resource of `k8s/devops/kustomization.yaml`.

#### Scenario: Rendered no-op template
- **WHEN** a person renders `k8s/devops` with `kubectl kustomize`
- **THEN** the render holds WorkflowTemplate `devops-cli-noop` with `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor` and the sharded item mutex, and `argo lint --offline` accepts it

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

### Requirement: Exit handler checks for late pods
WorkflowTemplate `branch-gate` SHALL set `spec.onExit` to a template `late-pod-check`. That template SHALL run `devops k8s argo-late-pod-check` for its own Workflow. The exit handler SHALL run after the DAG ends, also when the Workflow deadline has passed. A late pod, or a failed cluster read, SHALL fail the exit handler and so the Workflow. The `join` pod SHALL not run the check.

#### Scenario: Workflow and RBAC manifest validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** the three hooks exit 0. Kube-linter accepts the rendered `k8s/devops` base with `k8s/devops/rbac-branch-gate.yaml`. Argo lint accepts `k8s/devops/workflowtemplate-branch-gate.yaml`. These hooks prove that the manifests are valid. They do not prove the read-only requirement.

#### Scenario: Exit handler runs after the Workflow deadline
- **WHEN** an agent submits a temporary WorkflowTemplate copy with `activeDeadlineSeconds: 60`, a step that sleeps 300 s, and an `onExit` template that prints one line, and runs `kubectl -n devops get workflow <name> -o json | jq -e '.status.phase == "Failed" and ([.status.nodes[] | select(.name | endswith(".onExit")) | .phase] == ["Succeeded"])'`
- **THEN** the `jq` command exits 0, so the exit handler pod ran after the deadline, and it exits 1 when no exit handler pod ran.

### Requirement: Exit handler pod reads the cluster with read-only access
WorkflowTemplate `branch-gate` SHALL use ServiceAccount `branch-gate`. Its namespaced Role SHALL allow only `get` and `list` on `pods` and `events`, and `get` on `pods/log`. The Role SHALL hold no Secret, no `pods/exec`, no `create` and no `delete`. The WorkflowTemplate SHALL keep `automountServiceAccountToken: false`. Only the `late-pod-check` template SHALL mount a projected token.

#### Scenario: The Role is read-only after the manifests sync
- **WHEN** an agent runs `for c in "get secrets" "create pods/exec" "delete pods" "create pods"; do kubectl auth can-i $c --as=system:serviceaccount:devops:branch-gate -n devops; done` and then `for c in "get pods" "list events" "get pods/log"; do kubectl auth can-i $c --as=system:serviceaccount:devops:branch-gate -n devops; done`
- **THEN** the first loop prints `no` four times, and the second loop prints `yes` three times. A Role that holds a wider verb or resource prints `yes` in the first loop, so the check fails.

#### Scenario: Only the exit handler template mounts a token
- **WHEN** an agent runs `kubectl get workflowtemplate branch-gate -n devops -o json | jq -e '[.spec.templates[] | select(any(.volumes[]?; .name | startswith("kube-api-access"))) | .name] == ["late-pod-check"]'`
- **THEN** the command exits 0, and it exits 1 when another template holds a token volume or the exit handler holds none.

### Requirement: Pending an agent after the release
An agent SHALL name the cause from one new late pod with its pod events and container times. The agent SHALL record the cause in one comment on issue #9954 with the marker `<!-- devops-roadmap-agent-result -->`.

#### Scenario: Post-release live read
- **WHEN** an agent runs `devops k8s argo-late-pod-check --namespace devops --workflow <workflow>` earliest 1 min and latest 45 min after the next branch-gate run that reports a late pod. The 45 min limit keeps the read inside the 1 h Workflow TTL.
- **THEN** the command prints the pod events, the main container start and finish times, the summary time and the delay for a late pod. The agent records the cause in the issue.

### Requirement: A manifest names only options of its command
A `devops` command line in a manifest of `k8s/devops/` SHALL name only long options that the command has.

#### Scenario: A manifest names an unknown option
- **WHEN** a manifest passes an option that the command does not have
- **THEN** the test `tests/k8s/test_manifest_cli_options.py` fails

### Requirement: Shard the item mutex names of roadmap WorkflowTemplates
Every WorkflowTemplate in `k8s/devops` whose mutex name holds the item number SHALL use one of 16 shard names for each repository and row, `<row>-<lock>-shard-<k>` or `item-<repo>-shard-<k>`, where `<k>` is the item number modulo 16. The mutexes `intake-<repo>` and `task-<repo>` SHALL stay per-repository because they hold no item. The controller lock set SHALL stay bounded over 7 days with the same work.

#### Scenario: Template schema and lint checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run on the five changed WorkflowTemplates
- **THEN** both commands exit 0 and report no schema or lint error for those templates

#### Scenario: Bounded lock names after the release
- **WHEN** between 7 and 14 days after the release an agent runs `kubectl get workflowtemplate -n devops -o yaml` and `uv run devops prometheus query 'count by (lock_name) (argo_workflows_locks_taken_total)'`
- **THEN** each `synchronization.mutexes` entry of the five templates uses the sharded expression, and each `lock_name` label is a shard 0 to 15 of one of those rows and repositories, with no item number

#### Scenario: Flat working set over 7 days
- **WHEN** on each of 7 days after the release an agent runs `uv run devops prometheus query 'max_over_time(container_memory_working_set_bytes{container="controller",namespace="argo-workflows"}[7d])'` and `uv run devops prometheus query 'count(argo_workflows_locks_taken_total)'`
- **THEN** the working set stays flat at its first-day plateau, and the lock-name count does not grow with the items that the Service works

### Requirement: An init container beside a model phase has the Argo volume read only
A WorkflowTemplate of `k8s/devops` that runs a model phase in an init container SHALL set a `podSpecPatch` that mounts the volume `var-run-argo` at `/var/run/argo` with `readOnly: true` in each init container that the template declares. A model phase is an init container that reads `DEVOPS_CLI_AI_API_KEY` and has no `restartPolicy: Always`.

#### Scenario: Each template of the folder
- **WHEN** `tests/k8s/test_argo_volume_read_only.py` reads each `workflowtemplate-*.yaml` of `k8s/devops`
- **THEN** it finds a model phase in an init container of `roadmap-alternatives` and of `roadmap-resolve`, and each init container of these templates has the patch

#### Scenario: A template with no patch for one container
- **WHEN** the test reads a copy of `roadmap-alternatives` with no patch, and a copy whose patch keeps write access for `agent`
- **THEN** it names `prepare` and `agent` for the first copy, and `agent` for the second

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads a pod of the next Workflow of `roadmap-alternatives` and of `roadmap-resolve` after the release
- **THEN** each init container of the template has `readOnly: true` for `/var/run/argo`, and the Workflow ends Succeeded

### Requirement: The agent pods of the roadmap run in the gVisor sandbox
The template of WorkflowTemplates `roadmap-implement` and `roadmap-stage` that runs the phase `agent` SHALL set `runtimeClassName: gvisor` in its `podSpecPatch`, and SHALL start the container of that phase with `tini -s -- devops`. The template `prepare` of `roadmap-implement` SHALL select the nodes of that RuntimeClass, because the claim `run` binds to its node.

#### Scenario: The committed templates
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops` and lints it
- **THEN** the check `agent-pod-sandbox` gives no finding

#### Scenario: A template loses a part of the sandbox
- **WHEN** the render of one of the two templates has no line `runtimeClassName: gvisor`, starts the agent with no `tini -s`, has no container of the phase `agent`, or has no node selector on `prepare`
- **THEN** the check `agent-pod-sandbox` names the template

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads `uname -r` in the container `main` of the `agent` pod of `roadmap-implement` and in the container `agent` of the pod of `roadmap-stage`
- **THEN** both kernel versions end with `-gvisor`

### Requirement: An Argo step under gVisor shares the volume of the executor
Each template of a WorkflowTemplate whose pod runs under RuntimeClass `gvisor` SHALL set the annotations `dev.gvisor.spec.mount.var-run-argo.share: pod`, `dev.gvisor.spec.mount.var-run-argo.type: bind` and `dev.gvisor.spec.mount.var-run-argo.options: rw`. Without them, the Argo executor gets no file event at the end of a container.

#### Scenario: A template under the class has no annotation
- **WHEN** the `podSpecPatch` of a template or of its WorkflowTemplate names the class, and one of the three annotations is missing or has another value
- **THEN** the check `gvisor-argo-volume` names the WorkflowTemplate

#### Scenario: Pending an agent after the release
- **WHEN** the container `main` of a step under the class ends with exit code 0
- **THEN** the step has the phase Succeeded 10 s later at most

### Requirement: An agent pod under gVisor shares its large volumes in the sandbox
The template of `roadmap-stage` SHALL set the annotations `dev.gvisor.spec.mount.<volume>.share: pod`, `.type: bind` and `.options: rw` for the volumes `run`, `agent-tmp` and `agent-home`. The template `agent` of `roadmap-implement` SHALL set them for the volumes `tmp` and `home`. No template SHALL set them for a volume that is a claim.

#### Scenario: The committed templates
- **WHEN** `kubectl kustomize k8s/devops` renders the two WorkflowTemplates
- **THEN** the render holds the three annotations for each of the five volumes, and none for the claim `run` of `roadmap-implement`

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads the trace of the first unit of `roadmap-stage` after the release
- **THEN** the unit ended Succeeded, and its longest `pre-commit` run took less than 93 s

### Requirement: The implement agent works in a clone that the sandbox holds
The agent phase of a runner SHALL copy the clone of `prepare` to the data folder and SHALL run the agent in that copy. When the run ends or an exception stops it, the phase SHALL put the issue branch of the copy in the clone of `prepare` before it writes the outcome.

#### Scenario: A run that ends well
- **WHEN** the agent commits in the copy and the phase ends
- **THEN** the issue branch of the clone of `prepare` is the last commit of the copy, and `publish` opens the draft from it

#### Scenario: An exception ends the run
- **WHEN** an exception ends the run after a commit, and the step starts again
- **THEN** the new run starts from that commit

#### Scenario: The issue branch does not go back
- **WHEN** the run ended and the fetch of the issue branch from the copy fails
- **THEN** the outcome is a stop with the error and the report of the agent

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads the `agent` time of 5 devops-cli implement units after the release
- **THEN** the median is at most 589 s, or the owner decides about the RuntimeClass of the job

### Requirement: Each container of an Argo pod under gVisor has limits
Each template of a WorkflowTemplate whose pod runs under RuntimeClass `gvisor` SHALL give a CPU limit and a memory limit above 0 to each of its containers, init containers and sidecars, and to the container `supervisor` of Argo in its `podSpecPatch`. Without one of them, the kubelet sets no limit for the pod, and no limit of a container holds.

#### Scenario: The committed templates
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops` and lints it
- **THEN** the check `gvisor-pod-limits` gives no finding

#### Scenario: A container has no limit
- **WHEN** the render of a template under the class has a container, an init container or a sidecar with no CPU limit, with no memory limit or with a limit of 0
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads the metrics of the kubelet for the pod of a stage unit and for the pod `agent` of an implement unit
- **THEN** each pod has a CPU quota and a memory limit, and both units end Succeeded

### Requirement: The patch of an Argo pod under gVisor has one fixed form
Each `podSpecPatch` that applies to a template under RuntimeClass `gvisor`, and that sets the class or names containers, SHALL have one fixed form: the class, then at most `dnsPolicy: None` with a `dnsConfig` that holds only `nameservers`, then only the container `supervisor` with its `resources`. So a patch cannot add a container without limits or take a limit away.

#### Scenario: The patch gives `supervisor` no limit
- **WHEN** the `podSpecPatch` that sets the class gives `supervisor` no CPU limit, no memory limit or a limit of 0
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate

#### Scenario: A patch has another form
- **WHEN** a `podSpecPatch` of the template or of the spec puts `limits` on another level, adds a container or changes the limits of another container
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate

### Requirement: Each retry template waits between its tries
Each template in `k8s/devops` that sets `retryStrategy` SHALL set `retryStrategy.backoff` with `duration: 30s` and `factor: "2"`, and SHALL keep its `limit` and `expression`. The 16 templates of 15 WorkflowTemplates that lacked `backoff` SHALL each get it.

#### Scenario: The render holds a backoff on every retry template
- **WHEN** `kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .spec.templates[]? | select(.retryStrategy and (.retryStrategy.backoff == null))] | length == 0'` runs
- **THEN** the command prints `true` and exits 0, and `kubectl kustomize k8s/devops | yq -o=json '.' | jq -r 'select(.kind == "WorkflowTemplate") | .metadata.name as $n | .spec.templates[]? | select(.retryStrategy and (.retryStrategy.backoff == null)) | "\($n)/\(.name)"'` prints no line

#### Scenario: Each backoff uses the stages of the existing templates
- **WHEN** `kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .spec.templates[]? | select(.retryStrategy and ((.retryStrategy.backoff.duration // "") != "30s" or (.retryStrategy.backoff.factor // "") != "2"))] | length == 0'` runs
- **THEN** the command prints `true` and exits 0

### Requirement: The waits fit the deadline and the start interval
The total retry wait of each template (210 s for `limit: "3"`, 90 s for `limit: "2"`) MUST stay below its WorkflowTemplate `activeDeadlineSeconds`. The start interval of its CronWorkflow or Service row MUST be at least that wait, or the starter MUST start no run while the earlier run is active: the CronWorkflow sets `concurrencyPolicy: Forbid`, or the submitter refuses a new Workflow while one runs.

#### Scenario: The waits fit each deadline
- **WHEN** `kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .metadata.name as $n | .spec as $s | .spec.templates[]? | select(.retryStrategy) | select((.retryStrategy.limit|tonumber) > 3 or $s.activeDeadlineSeconds <= 210)] | length == 0'` runs
- **THEN** the command prints `true` and exits 0, and the smallest `activeDeadlineSeconds` of a retry template is 600 s

#### Scenario: The waits fit each start interval or the starter forbids overlap
- **WHEN** the CronWorkflow schedules and `concurrencyPolicy` of `k8s/devops/cronworkflow-*.yaml`, the Service row intervals of `k8s/devops/configmap.yaml` and `src/devops_cli/roadmap/run.py`, and the `task` row guard of `src/devops_cli/roadmap/task_submit.py` are read beside `uv run devops k8s lint k8s/devops`
- **THEN** the lint exits 0 with no finding, every CronWorkflow sets `concurrencyPolicy: Forbid`, the smallest start interval of the 16 changed templates is 300 s from `cronworkflow-roadmap-sweep.yaml`, the `task` row starts at that sweep cadence and starts no second Workflow while one runs, and `rag-ingest` (180 s interval) starts no run while its 210 s of waits runs

### Requirement: The changed manifests pass kubeconform and the k8s lint
Each changed WorkflowTemplate MUST pass the `kubeconform` hook and the lint of `uv run devops k8s lint k8s/devops` with no failed file, and `argo lint --offline` MUST accept each Argo object of `k8s/devops`.

#### Scenario: The kubeconform hook accepts the rendered base
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and reports no failed file

#### Scenario: The stack lint accepts k8s/devops
- **WHEN** `uv run devops k8s lint k8s/devops` runs
- **THEN** the command exits 0 with no finding

#### Scenario: Argo lint accepts the templates
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and reports no lint error

### Requirement: Pending an agent after the rollout of the retry backoff
After the pull request merges and Argo CD syncs `k8s/devops`, an agent SHALL read the live WorkflowTemplates and SHALL post the output in one comment on #12066.

#### Scenario: The agent reads the live WorkflowTemplates
- **WHEN** an agent runs `kubectl -n devops get workflowtemplate -o json | jq -r '.items[] | .metadata.name as $n | .spec.templates[] | select(.retryStrategy and (.retryStrategy.backoff | not)) | "\($n)/\(.name)"'` at earliest 1 hour and at latest 7 days after the merge
- **THEN** the command prints no line, and the agent posts the output in one comment on #12066

### Requirement: Non-Throttling CPU Limits for Roadmap Batch Containers
The `k8s/devops/` manifests SHALL set `limits.cpu: "4"` on `publish` (`workflowtemplate-roadmap-implement.yaml`, `runner-sizes/base/cronjob-runner.yaml`, `workflowtemplate-roadmap-resolve.yaml`) and `prepare` (`runner-sizes/base/cronjob-runner.yaml`, `workflowtemplate-roadmap-resolve.yaml`), and `limits.cpu: "2"` on `clone` (`cronjob-research-sweep.yaml`) and `roadmap-incident` (`cronjob-roadmap-incident.yaml`), leaving `requests.cpu` unchanged.

#### Scenario: Rendered product base passes lint, schema, and Argo checks
- **WHEN** `uv run devops k8s lint k8s/devops`, `kubeconform`, and `argo lint --offline` run on `k8s/devops/`
- **THEN** all checks exit 0 and each updated container renders its raised CPU limit
