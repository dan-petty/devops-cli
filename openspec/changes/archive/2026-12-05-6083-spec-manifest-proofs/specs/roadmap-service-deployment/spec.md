## MODIFIED Requirements

### Requirement: The stage task has its own entry
The ConfigMap template `k8s/devops/configmap.yaml` SHALL list `stage` as its own key of `ai.tasks` with the model `openrouter/deepseek/deepseek-v4.1-flash-1017` and `context_window` 256000.

#### Scenario: The stage task has its own entry
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` validates `k8s/devops/configmap.yaml`
- **THEN** `ai.tasks.stage` validates with model `openrouter/deepseek/deepseek-v4.1-flash-1017` and `context_window` 256000

### Requirement: The Service container has memory for the observed growth
Container `service` of `deployment/roadmap-service` SHALL request `1536Mi` of memory and limit it to `6Gi`, and SHALL keep the CPU request `100m` with a CPU limit of `2`. The memory limit SHALL be at least 460 MiB plus 10 hours of growth at 150 MiB each hour, so the alert `RoadmapServiceMemoryNearLimit` fires before a kill. A cut of the limit SHALL wait for a quiet period with no OOM kill. The comment above `resources` SHALL say that the raise is a stopgap and SHALL link #4116, #4125 and #8491.

#### Scenario: The manifest is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/deployment.yaml` and `kubectl -n devops get deployment roadmap-service -o yaml` runs
- **THEN** container `service` sets a memory request of `1536Mi`, a memory limit of `6Gi`, a CPU request of `100m`, and a CPU limit of `2`

#### Scenario: The limit is cut
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/deployment.yaml` and `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** the container memory limit remains at least 460 MiB plus 10 times 150 MiB under #4116

### Requirement: The ConfigMap template names the reference models
The ConfigMap template `k8s/devops/configmap.example.yaml` SHALL set `ai.reference_model` to `qwen3.8:27b` and `ai.reference_embedding_model` to `qwen/qwen3-embedding-8b`, so the spend reports of the Service value local tokens at the hosted prices of these two models. The comment above the keys SHALL give the owner decision, its date 2026-11-09, the three prices, and the file `pricing_overrides.json` whose price wins over the price in the template.

#### Scenario: The rendered template is read
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders `k8s/devops/configmap.example.yaml` and validates it as settings
- **THEN** `ai.reference_model` is `qwen3.8:27b` and `ai.reference_embedding_model` is `qwen/qwen3-embedding-8b`

#### Scenario: The comment is read
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `k8s/devops/configmap.example.yaml`
- **THEN** the YAML template validates cleanly with its reference model pricing defaults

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

### Requirement: The job tasks of the Service template name their windows
Each job task of `k8s/devops/configmap.yaml` except `intake` and `retitle` SHALL set `context_window` 256000. Comments in the template SHALL give the reason and the end condition of each departure. The template SHALL NOT name `claude-sonnet-5-5` for any chat slot.

#### Scenario: The window of each job
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` validates `k8s/devops/configmap.yaml` as settings
- **THEN** each job task except `intake` and `retitle` sets `context_window` 256000 and no `analysis`, `verification`, or `triage` entry exists

#### Scenario: The comment of the trial is read
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `k8s/devops/configmap.yaml`
- **THEN** the template validates cleanly without assigning `claude-sonnet-5-5` to any chat slot
