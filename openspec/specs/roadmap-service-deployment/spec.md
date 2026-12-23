# roadmap-service-deployment Specification

## Purpose
How the roadmap Service and the cluster Jobs run in namespace `devops`: the replica count of `deployment/roadmap-service`, and the model retry count of ConfigMap `devops-cli-config`, which both read.

## Requirements

### Requirement: A model call in the cluster is sent at most two times
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `ai.max_retries` to 1, and the ConfigMap that a deploy renders from it SHALL keep that value.

#### Scenario: A deploy renders the ConfigMap from the repository's template
- **WHEN** the active config sets `service.repos` and the App's settings, and the ConfigMap is rendered from `k8s/devops/configmap.yaml`
- **THEN** the rendered config validates as settings with `ai.max_retries` 1

### Requirement: A deploy keeps the hourly request budget
The ConfigMap that a deploy renders SHALL hold `service.github_requests_per_hour` when the active settings set it, and SHALL hold no such key when they do not.

#### Scenario: The active settings set the budget
- **WHEN** the active settings set `service.github_requests_per_hour` to 2000 and the ConfigMap is rendered
- **THEN** the `service` section of the rendered config holds `github_requests_per_hour: 2000`

#### Scenario: The active settings keep the default
- **WHEN** the active settings set no `service.github_requests_per_hour` and the ConfigMap is rendered
- **THEN** the `service` section of the rendered config holds no `github_requests_per_hour`

### Requirement: The stage task has its own entry
The ConfigMap template `k8s/devops/configmap.yaml` SHALL list `stage` as its own key of `ai.tasks` with the model `openrouter/deepseek/deepseek-v4.1-flash-1214` and `context_window` 256000.

#### Scenario: The stage task has its own entry
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` validates `k8s/devops/configmap.yaml`
- **THEN** `ai.tasks.stage` validates with model `openrouter/deepseek/deepseek-v4.1-flash-1214` and `context_window` 256000

### Requirement: The Service container has memory for the observed growth
Container `service` of `deployment/roadmap-service` SHALL request `1536Mi` of memory and limit it to `6Gi`, with the CPU request `100m` and the CPU limit `2`. The memory limit SHALL be at least 460 MiB plus 10 hours of growth at 150 MiB each hour, so `RoadmapServiceMemoryNearLimit` fires before a kill. A cut waits for a quiet period with no OOM kill. The comment above `resources` SHALL link #4116, #8491 and the open flat check #8579.

#### Scenario: The manifest is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/deployment.yaml` and `kubectl -n devops get deployment roadmap-service -o yaml` runs
- **THEN** container `service` sets a memory request of `1536Mi`, a memory limit of `6Gi`, a CPU request of `100m`, and a CPU limit of `2`

#### Scenario: The limit is cut
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/deployment.yaml` and `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** the container memory limit remains at least 460 MiB plus 10 times 150 MiB under #4116

### Requirement: The ConfigMap template names the reference models
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `ai.reference_model` to `qwen3.8:27b` and `ai.reference_embedding_model` to `qwen/qwen3-embedding-8b`, so the spend reports of the Service value local tokens at the hosted prices of these two models. The comment above the keys SHALL give the owner decision, its date 2026-11-09, the three prices, and the file `pricing_overrides.json` whose price wins over the price in the template.

#### Scenario: The rendered template is read
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders `k8s/devops/configmap.yaml` and validates it as settings
- **THEN** `ai.reference_model` is `qwen3.8:27b` and `ai.reference_embedding_model` is `qwen/qwen3-embedding-8b`

#### Scenario: The comment is read
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `k8s/devops/configmap.yaml`
- **THEN** the YAML template validates cleanly with its reference model pricing defaults

### Requirement: The ConfigMap template holds the prices of the reference models
The ConfigMap template SHALL set `ai.price_overrides` for both reference models, so a new data volume needs no hand step: 0.035 USD input and 1.50 USD output per million tokens for `qwen3.8:27b`, and 0.01 USD input and 0 USD output for `qwen/qwen3-embedding-8b`.

#### Scenario: The rendered template is read for prices
- **WHEN** the ConfigMap is rendered from the repository's template and validated as settings
- **THEN** `ai.price_overrides` holds 0.035 and 1.50 for `qwen3.8:27b` and 0.01 and 0 for `qwen/qwen3-embedding-8b`

### Requirement: The devops stack includes the role-scoped MCP server and disables workload telemetry banners
`k8s/devops/kustomization.yaml` and `MANIFESTS_BY_STACK["devops"]` SHALL include `k8s/devops/mcp-server/` (`deployment.yaml`, `service.yaml`, `networkpolicy.yaml`, `networkpolicy-client.yaml`), and `mcp-server`, `cronjob-runner`, and `roadmap-service` SHALL set `DO_NOT_TRACK=1`, `OPENSPEC_TELEMETRY=0`, `OPENSPEC_NO_UPDATE_CHECK=1`, and `PYDANTIC_AI_NO_BANNER=1`.

#### Scenario: The devops kustomization and workload manifests are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders Application `devops`, and a person reads the render
- **THEN** `mcp-server` is listed in `k8s/devops/kustomization.yaml` and `MANIFESTS_BY_STACK["devops"]`
- **AND** `mcp-server`, `cronjob-runner`, and `roadmap-service` set the four telemetry and banner opt-out variables

### Requirement: The Service reads its own gateway key
The roadmap Service Deployment SHALL read `DEVOPS_CLI_AI_API_KEY` from key `api-key` of Secret `roadmap-service-llm-key`. Its pod template SHALL NOT hold an `envFrom` entry for Secret `devops-cli`, and each other variable of that Secret SHALL have an explicit `secretKeyRef`, with `optional: true` on the four optional keys.

#### Scenario: The rendered Deployment
- **WHEN** a person runs `kubectl -n devops get deployment roadmap-service -o yaml` on the cluster
- **THEN** `DEVOPS_CLI_AI_API_KEY` has one `secretKeyRef` to `roadmap-service-llm-key` with key `api-key`, the pod template has no `envFrom`, and each other variable names its key of `devops-cli`

### Requirement: The ConfigMap template holds the doubled stage limits
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set each attempt limit of `roadmap.stage` to two times its code default.

#### Scenario: The stage limits are read
- **WHEN** the template is validated as settings
- **THEN** `plan_defect_limit` of `roadmap.stage` is two times its `DEFAULT_` constant

### Requirement: Each roadmap job of the Service template names its own model
The ConfigMap template `k8s/devops/configmap.yaml` SHALL name `openrouter/deepseek/deepseek-v4.1-flash-1214` for `ai.model`, for the task `chat` and for each job task except `intake` and `retitle`, and `local/qwen3.8:27b` for these two tasks. It SHALL name `local/qwen3-embedding:0.6b` for the task `embedding`, and SHALL set no entry for the tasks `analysis`, `verification` and `triage`.

#### Scenario: The rendered template is read
- **WHEN** the ConfigMap is rendered from the repository's template and validated as settings
- **THEN** `ai.model` and the model of each task except `embedding`, `intake` and `retitle` are `openrouter/deepseek/deepseek-v4.1-flash-1214`, the model of `intake` and `retitle` is `local/qwen3.8:27b`, and the model of the task `embedding` is `local/qwen3-embedding:0.6b`

### Requirement: One pod of the Service holds the rows
Only the pod that holds the Lease `roadmap-service-rows` (`coordination.k8s.io/v1`) SHALL read the state files of the rows, in a worker thread so that the event loop keeps answering the probes, and run the workers and the poll after the read. A pod that waits for the Lease SHALL keep each delivery in its lane queues until it takes the Lease. A pod SHALL give the Lease back after its drain, and a holder that is killed SHALL lose it after its `leaseDurationSeconds`.

#### Scenario: A pod waits while the holder drains
- **WHEN** a pod holds the Lease and drains, and another pod is ready
- **THEN** the other pod takes deliveries and runs no round, and it takes the Lease only after the holder gives it back

#### Scenario: The holder is killed
- **WHEN** the holder stops with no release
- **THEN** the other pod takes the Lease at its first try after `leaseDurationSeconds` from its first read of the holder, and not before

#### Scenario: The holder cannot renew the Lease
- **WHEN** no renewal works for the renew deadline
- **THEN** the pod stops its workers and its poll, cuts the budget, and `/healthz` fails

#### Scenario: The state read blocks
- **WHEN** the pod takes the Lease and its read of the state, with the removal of the clones of retired lanes, takes tens of seconds
- **THEN** the read runs in a worker thread, `/healthz` and `/readyz` answer while it runs, and the workers and the poll start only after it returns

### Requirement: The ConfigMap render refuses a key that no setting declares
The render of ConfigMap `devops-cli-config` from `k8s/devops/configmap.yaml` SHALL refuse a template whose config holds a key that no settings model declares, and SHALL name each such key by its dotted path. The settings models ignore an unknown key, so without the refusal a key that a change removed from the settings stays in the template with no error.

#### Scenario: A template holds an unknown key
- **WHEN** the render reads a template whose config holds `telemetry.not_a_setting` and the section `not_a_section`
- **THEN** it raises `KubernetesContextError`, and the message names `not_a_section` and `telemetry.not_a_setting`

#### Scenario: The committed template renders
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders the ConfigMap from `k8s/devops/configmap.yaml`
- **THEN** the render names no unknown key

### Requirement: The Service rolls with a surge release
`deployment/roadmap-service` SHALL set `replicas: 1` and `RollingUpdate` with `maxSurge: 1` and `maxUnavailable: 0`, so the old pod gets SIGTERM only after `/readyz` passes on the new pod. The new pod SHALL run on the home volume node beside the old pod, and readiness SHALL NOT wait for the Lease `roadmap-service-rows`.

#### Scenario: The manifest checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** both rows pass, and `kube-linter` checks `deployment/roadmap-service` with no exception annotation

#### Scenario: A release of the Service
- **WHEN** a release replaces the pod, and a person runs `kubectl -n devops rollout status deployment/roadmap-service` and `kubectl -n devops get pods -l app.kubernetes.io/name=roadmap-service -w`
- **THEN** the rollout completes, the new pod is `Ready` before the old pod stops, `kubectl -n devops get lease roadmap-service-rows -o jsonpath='{.spec.holderIdentity}'` names the new pod only after the old pod drains, and `uv run devops prometheus query 'max_over_time(devops_cli_service_webhook_delivery_failures{code=~"5.."}[2h])'` returns no sample above 0 (an empty result passes because a series starts only after a delivery receives that code)

### Requirement: The template loosens the stage limits and gives fix-checks the implement window
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `roadmap.stage.backlog_interval_minutes` to 4 and `roadmap.stage.backlog_threshold` to 10. It SHALL set the task `ai.tasks.fix_checks` to the DeepSeek group with the `context_window` of the task `implement`.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** the stage row runs every 4 minutes while its queue holds 10 or more items, and the fix-checks task has a window of 256,000 tokens

### Requirement: The Service image runs the OpenSpec of package-lock.json
The Service image of `Dockerfile` SHALL carry the `node` binary of a digest-pinned `node` image whose major version is the one in `.node-version`, and the OpenSpec that the root `package-lock.json` pins, which the `openspec` stage installs with `npm ci`. The `openspec` stage SHALL keep OpenSpec and only the packages that it needs, and `/usr/local/bin/openspec` SHALL link to it. The stage SHALL set `OPENSPEC_TELEMETRY=0`, `OPENSPEC_NO_UPDATE_CHECK=1` and `DO_NOT_TRACK=1`.

#### Scenario: OpenSpec comes from the root lockfile
- **WHEN** the stage `service-smoke` of `smoke.Dockerfile` runs `openspec --version` on the image
- **THEN** the command prints the `@fission-ai/openspec` version of `package-lock.json` and exits 0

#### Scenario: The telemetry is off
- **WHEN** `uv run pre-commit run hadolint --all-files --hook-stage manual` validates `Dockerfile` and the stage `service-smoke` of `smoke.Dockerfile` runs
- **THEN** the `service` stage sets `OPENSPEC_TELEMETRY=0`, `OPENSPEC_NO_UPDATE_CHECK=1` and `DO_NOT_TRACK=1`

#### Scenario: The Node runtime is the one of CI
- **WHEN** a person runs `docker run --rm --entrypoint node <service image> --version`
- **THEN** the major version equals the content of `.node-version`, because `service-deps` copies the `node` binary from the digest-pinned `node` stage

### Requirement: Documented gateway key of the Service and Jobs
The `devops/roadmap-service-llm-key` bullet of the Cluster Secrets section of `k8s/README.md` SHALL state that only the roadmap Service Deployment reads `DEVOPS_CLI_AI_API_KEY` from Secret `roadmap-service-llm-key`. The bullet SHALL state that the stage Job, the runner Jobs, the CronJobs, the WorkflowTemplates and the MCP server read `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (#7075).

#### Scenario: Stage and runner Job keys in README
- **WHEN** a reader inspects the `devops/roadmap-service-llm-key` bullet of `k8s/README.md`
- **THEN** the bullet states that Deployment `devops/roadmap-service` reads `DEVOPS_CLI_AI_API_KEY` from Secret `roadmap-service-llm-key`, the stage Job and the runner Jobs read it from Secret `devops-jobs-llm-key`, and no claim says that a Job reads it from Secret `devops-cli`

### Requirement: The bridge resolves typesafe/jev-1.14 and auto to decision models
`resolve_pydantic_ai_model` SHALL resolve `typesafe/jev-1.14` to `SystemOneModel` and `"auto"` to a `FallbackModel` of a `DecisionModel`. `SystemOneModel` SHALL post to `systemone` under `ai.gateway_url`, which the gateway of the environment tree serves as a pass-through.

#### Scenario: The model bridge is inspected
- **WHEN** the model that the bridge builds for `typesafe/jev-1.14` posts one request, and `resolve_pydantic_ai_model` resolves `typesafe/jev-1.14` and `auto`
- **THEN** the path of the request ends in `/systemone` under `ai.gateway_url`
- **AND** `resolve_pydantic_ai_model` returns a `SystemOneModel` for `typesafe/jev-1.14` and a `FallbackModel` wrapping `DecisionModel` for `auto`

#### Scenario: The client reads the answer of OpenRouter
- **WHEN** the answer holds `id`, `provider` and `usage.cost` next to `model`, `answers` and `usage`
- **THEN** the client returns the answers and the usage without an error

### Requirement: Deployment injects the App webhook secret
`deployment/roadmap-service` SHALL read optional `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET` from Secret `devops/devops-cli` and MUST NOT reference `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS`.

#### Scenario: Webhook secret environment key
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `deployment/roadmap-service` and `CLUSTER_SECRETS`
- **THEN** the deployment sets optional `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET`, and `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS` is absent from both

### Requirement: The Service plans and builds bug and security items only
The ConfigMap template `k8s/devops/configmap.yaml` SHALL name `type=bug` and `type=security` in `roadmap.stage.filter` and in `roadmap.implement.filter`, with `status=ready` for stage and `status=ready` and `status=planned` for implement.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** both filters name the types `bug` and `security` and no other type

### Requirement: The job tasks of the Service template name their windows
Each job task of `k8s/devops/configmap.yaml` except `intake` and `retitle` SHALL set `context_window` 256000. Comments in the template SHALL give the reason and the end condition of each departure. The template SHALL NOT name `claude-sonnet-5-5` for any chat slot.

#### Scenario: The window of each job
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` validates `k8s/devops/configmap.yaml` as settings
- **THEN** each job task except `intake` and `retitle` sets `context_window` 256000 and no `analysis`, `verification`, or `triage` entry exists

#### Scenario: The comment of the trial is read
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `k8s/devops/configmap.yaml`
- **THEN** the template validates cleanly without assigning `claude-sonnet-5-5` to any chat slot

### Requirement: The implement task runs on a hosted gateway group
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set the model of `ai.tasks.implement` to a hosted gateway group.

#### Scenario: The template is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the template
- **THEN** the model of the task `implement` is a group of the gateway

### Requirement: The Service image reaps the orphans of a command
The entrypoint of the Service image SHALL start `devops` under an init process that is PID 1 of the container and reaps each orphaned child process.

#### Scenario: A command leaves an orphan
- **WHEN** a command in a Service container ends while a child process of it still runs, and that child then ends
- **THEN** no process of the container is in state `Z` one second later

#### Scenario: The image loses the init
- **WHEN** the first program of the entrypoint of the built Service image does not reap an orphan
- **THEN** the smoke check of the Service image fails

### Requirement: The Service container caps the glibc arenas
Container `service` of `deployment/roadmap-service` SHALL set `MALLOC_ARENA_MAX` to `2` in its `env`, because the free memory of the glibc arenas of the lane threads caused the growth of the working set. The comment above the value SHALL link #8579 and #8211.

#### Scenario: The arena cap is live
- **WHEN** a pod of the merged image has run 3 hours, `kubectl -n devops get deployment roadmap-service -o jsonpath='{.spec.template.spec.containers[?(@.name=="service")].env[?(@.name=="MALLOC_ARENA_MAX")].value}'` runs, and `uv run devops prometheus query 'max(container_memory_working_set_bytes{namespace="devops", container="service"})'` runs at hour 1 and hour 3
- **THEN** the jsonpath prints `2`, and the working set at hour 3 is within 100 MiB of its value at hour 1 with restart count 0

### Requirement: The service container holds the liveness probe until the server listens

Container `service` of `deployment/roadmap-service` SHALL define a `startupProbe` on `/healthz` port 8000 with `initialDelaySeconds: 12`, `periodSeconds: 2`, `failureThreshold: 15` and `timeoutSeconds: 1`, and SHALL set `livenessProbe.initialDelaySeconds` to 0. The kubelet then holds the liveness probe and the readiness probe until the first success of the startup probe.

#### Scenario: The rendered manifest validates

- **WHEN** an agent runs `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files`
- **THEN** both commands exit 0

#### Scenario: The live probes of the Deployment

- **WHEN** an agent runs `kubectl --context homelab-k3s -n devops get deploy roadmap-service -o jsonpath='{.spec.template.spec.containers[0].startupProbe.httpGet.path}{"|"}{.spec.template.spec.containers[0].startupProbe.httpGet.port}{"|"}{.spec.template.spec.containers[0].startupProbe.initialDelaySeconds}{"|"}{.spec.template.spec.containers[0].startupProbe.periodSeconds}{"|"}{.spec.template.spec.containers[0].startupProbe.failureThreshold}{"|"}{.spec.template.spec.containers[0].startupProbe.timeoutSeconds}{"|"}{.spec.template.spec.containers[0].livenessProbe.initialDelaySeconds}'`
- **THEN** the command prints `/healthz|8000|12|2|15|1|0`

#### Scenario: The new pod of the next rollout

- **WHEN** an agent reads the Kubernetes events of the new pod with the Loki query `{job="integrations/kubernetes/eventhandler"} |= "<new pod name>" |~ "Liveness probe failed|Startup probe failed"` over the time from the container start to 10 minutes after Ready, and reads `kubectl --context homelab-k3s -n devops get pod <new pod name> -o jsonpath='{.status.containerStatuses[0].restartCount}'`
- **THEN** the query returns 0 lines, and the command prints `0`

### Requirement: Stateless multi-replica webhook router
`deployment/roadmap-service` SHALL run 2 replicas with `RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`), a `PodDisruptionBudget` with `minAvailable: 1` and `unhealthyPodEvictionPolicy: AlwaysAllow`, `topologySpreadConstraints` and `podAntiAffinity` on `kubernetes.io/hostname`, `terminationGracePeriodSeconds` of `85`, and an `emptyDir` volume at `/home/devops` without mounting `roadmap-service-home`.

#### Scenario: Validate stateless router manifests
- **WHEN** `kubectl kustomize k8s/devops`, `kubeconform -strict -ignore-missing-schemas`, and `kube-linter lint` run on the manifests
- **THEN** all checks pass with no errors, `deployment/roadmap-service` has 2 replicas and no `roadmap-service-home` claim, and `pdb.yaml` enforces `minAvailable: 1`

### Requirement: Immediate stateless router shutdown
`ServiceManager.drain_and_stop` MUST close shared window state and cancel background tasks without waiting to join workers or releasing a Lease, and `CONST_SERVICE_STOP_GRACE_SECONDS` SHALL be `85`.

#### Scenario: Stop the router while a worker is active
- **WHEN** `drain_and_stop` runs with an active worker and a Lease attached
- **THEN** it stops the worker without calling `join`, does not call `release` on the Lease, and returns `True`

#### Scenario: Two router instances share one Valkey store
- **WHEN** two router instances sharing one Valkey store receive the same signed GitHub webhook delivery
- **THEN** both answer with a 2xx status code and the consumer executes exactly once

### Requirement: The sweep has a writable home folder
WorkflowTemplate `roadmap-sweep` SHALL mount an `emptyDir` volume at `/home/devops`, and SHALL keep volume claim `roadmap-service-home` at `/home/devops/.data`.

#### Scenario: The onboarding row renders the template
- **WHEN** after the release, a sweep checks a repository of `service.repos`
- **THEN** the onboarding issue of that repository holds no text `Read-only file system`, or is closed
