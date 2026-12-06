# Proposal: #8456

## Why

The daily CronWorkflow `grade-check` cannot read Loki, and its first run is due on 2026-12-05 at 05:15 UTC, so it fails. `run_grade_check` takes the Loki address from the setting `loki.url` (`src/devops_cli/roadmap/steps/grade_check.py:857`). `resolve_loki_url` raises "Loki URL is not configured" when the setting is empty (`src/devops_cli/k8s/logql.py:448-457`), and the command then exits 1 (`src/devops_cli/commands/roadmap_step_grade_check.py:75`). The mode is `plan` by default (`src/devops_cli/config/defaults.py:1246`), and the CronWorkflow runs `devops roadmap step grade-check --all --confirm` with no dry run, so each run reads the setting and fails. ConfigMap `devops-cli-config` sets `argocd.url` and `grafana.url` (`k8s/devops/configmap.yaml:156-161`) and no `loki.url`, and the WorkflowTemplate mounts that ConfigMap and the overrides ConfigMap alone (`k8s/devops/workflowtemplate-grade-check.yaml:88-91`).

The issue names three further faults:

- The ingress policy of namespace `logging` admits TCP 3100 only from Grafana, Alloy and the OpenTelemetry collector. So the grade-check pods also need an ingress change, and `dan-petty/homelab#276` tracks it. That policy is not a file of this repository.
- The policy `roadmap-service-jobs` refuses `app.kubernetes.io/component: project-review` on a Service Job that is not a stage Job, and it accepts `grade-check` (`k8s/devops/roadmap-service/admissionpolicy.yaml:272-286`). Loki has no authentication, and NetworkPolicy `grade-check-loki-egress` admits each pod with that label to Loki on TCP 3100 (`k8s/devops/networkpolicy-grade-check.yaml:10-22`). So ServiceAccount `roadmap-service` can make a Job that reads every log of the cluster.
- `docs/CLUSTER.md:9` says that commands which need Qdrant do not run as cluster Jobs. Rule 3 of `devops-default-perimeter-egress` admits Qdrant on TCP 6333 (`k8s/devops/networkpolicy.yaml:77-86`), so the sentence is wrong. The sentence also does not name Loki, which no perimeter rule reaches.

## What Changes

- `k8s/devops/configmap.yaml` sets `loki.url` to `http://loki.logging.svc.cluster.local:3100`, beside `grafana.url`, with a comment that names the Loki Service in namespace `logging` on TCP 3100. Then each Loki reader in a cluster Job finds the address in one place.
- `k8s/devops/configmap-sandbox.yaml` sets the same `loki.url`. The file is the credential-free copy of the same configuration, and `tests/k8s/test_k8s_configmap.py::test_the_sandbox_config_is_the_base_config_without_its_credentials` compares the two. The issue names the first file alone, and the comparison fails without the second.
- `k8s/devops/roadmap-service/admissionpolicy.yaml` refuses `app.kubernetes.io/component: grade-check` on a Service Job that is not a stage Job, with the rule that refuses `project-review`. Its comment above the rule and its message name `grade-check`.
- `docs/CLUSTER.md:9` names the services that a cluster Job reaches and the ones that it does not: Qdrant on TCP 6333 for each Job but the planner run Job, Prometheus on TCP 9090 for the pod of CronJob `openrouter-reconcile`, Loki only through an egress rule, today the grade-check pods after the logging policy of `dan-petty/homelab` admits them, and Grafana and Argo CD for no Job. A repository checkout reaches only the planner run Job, which mounts the claim read only. The issue recommends that the sentence names Prometheus and a repository checkout as out of reach. That is not true of the Jobs of this base: `openrouter-reconcile-egress` admits the pod of CronJob `openrouter-reconcile` to Prometheus on TCP 9090, and CronJob `roadmap-service/cronjob-planner-run.yaml` mounts claim `roadmap-service-home` at `/repo` read only. The plan writes the sentence that is true and keeps the four services that the issue names.
- The delta of `devops-configmap-layering` ADDS one requirement for the key of the two ConfigMaps.
- The delta of `roadmap-implement-runner` MODIFIES the requirement "The policy keeps a Job of the Service from reaching beyond its pod", so it refuses `grade-check` too.
- The delta of `k8s-network-policies` ADDS one requirement for the sentence of `docs/CLUSTER.md`.
- The change writes no code, no setting and no test. A manifest and a document are observable, so the change carries a delta: the ConfigMap data, the refusal message of the policy and the document text are what a person and the API server read. The owner decision of 2026-11-16 refuses a test of a manifest value, so each manifest scenario names a validator command or the live check of the issue, and no scenario names a test that reads the file.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `devops-configmap-layering`: ADDS the requirement "The devops ConfigMaps hold the Loki address", so `devops-cli-config` and `devops-cli-config-sandbox` hold `loki.url` beside `grafana.url`.
- `roadmap-implement-runner`: MODIFIES the requirement "The policy keeps a Job of the Service from reaching beyond its pod", so a Service Job that is not a stage Job also refuses `app.kubernetes.io/component: grade-check`, and the message of the rule names it.
- `k8s-network-policies`: ADDS the requirement "The cluster document names what a cluster Job reaches", so `docs/CLUSTER.md` names Qdrant as reachable, Prometheus as reachable from the pod of CronJob `openrouter-reconcile`, Loki as reachable only through an egress rule, and Grafana and Argo CD as out of reach.

## Impact

- Manifests: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- Documents: `docs/CLUSTER.md`.
- No code under `src/`, no test, no dependency, no new setting: `loki.url` is a declared setting (`src/devops_cli/config/settings.py:614-619`), and `resolve_loki_url` already reads it.
- The live cluster: Argo CD syncs the two ConfigMaps and the policy with Application `devops` after the release, so the grade-check Workflow reads the address and the API server refuses the label. A live grade-check run also needs the ingress policy of namespace `logging`, which `dan-petty/homelab#276` owns: no change in this repository can make that run pass alone.
- `devops k8s deploy-stack --stack devops` renders `devops-cli-config` from the checked-in template, and the render keeps each key of the template that a setting declares (`src/devops_cli/k8s/configmap.py:101-154`), so the key survives that path too.

## Feasibility

The premise holds against this checkout, at `kubectl` client v1.37.3 and Kustomize v5.8.1:

- `kubectl kustomize k8s/devops` exits 0 and renders ConfigMap `devops-cli-config` with `grafana.url` at the line `url: http://grafana.monitoring.svc.cluster.local:80` and no `loki.url`. `kubectl kustomize k8s/devops | grep -c loki` prints 1, the name `grade-check-loki-egress`. The render is the command that acceptance criterion 1 names.
- `resolve_loki_url` reads the setting and raises when it is empty: `src/devops_cli/k8s/logql.py:448-457` holds `configured = load_settings().loki.url` and raises ``KubernetesLoggingError("Loki URL is not configured. Set `loki.url`, or pass `--loki-url`.")``. `src/devops_cli/config/settings.py:614-619` declares `LokiConfig.url`, so the setting is valid and the docs check accepts a code span that names it.
- The mode `plan` is the default: `src/devops_cli/config/defaults.py:1246` holds `DEFAULT_ROADMAP_GRADE_CHECK_MODE: RowMode = "plan"`. The issue cites line 1298 of that file, and the constant is at line 1246 in this checkout.
- The WorkflowTemplate mounts ConfigMap `devops-cli-config` and `devops-cli-config-overrides` at `/config` and sets `DEVOPS_CLI_CONFIG=/config/devops-cli.yaml` (`k8s/devops/workflowtemplate-grade-check.yaml:57-93`), so a key of that ConfigMap reaches the step.
- The two ConfigMaps must hold the same key. A probe of the plan run loads both committed files and calls `drop_credential_keys` on the base: it prints `equal now: True`, then `equal with loki in base only: False`, then `equal with loki in both: True`. So the sandbox file needs the key, or the comparison test fails.
- The refusal rule and its message are at `k8s/devops/roadmap-service/admissionpolicy.yaml:272-286`, and the comment above them is at lines 267-271. The message holds `is never project-review.`, and the expression holds `!= "project-review"`. The rule of `grade-check` extends the same conjunct.
- `k8s/devops/networkpolicy-grade-check.yaml:10-12` selects the label `app.kubernetes.io/component: grade-check` alone, and lines 15-22 admit namespace `logging` on TCP 3100. No other policy of `k8s/devops/` admits a Job pod to Loki: `git grep -n "metadata.name: logging" k8s/devops/` gives that one line.
- The row names of the CI check are `kube-linter` and `docs`, and no row is named `k8s`: `uv run devops ci --check --only k8s` prints `Unknown check row: 'k8s'. Valid rows: ... kube-linter`. The design section that the refine step added to the issue names `uv run devops ci --check --only k8s`; this plan uses the rows that exist, `uv run devops ci --check --only kube-linter` and `uv run devops ci docs`.
- The census of the services that the issue names, decided one by one against the manifests of `k8s/devops/`, from `git grep -n "metadata.name: monitoring\|metadata.name: argocd\|metadata.name: logging" k8s/devops/` (5 lines) and `git grep -ln "persistentVolumeClaim:" k8s/devops/` (2 files): Qdrant is reachable, by rule 3 of `devops-default-perimeter-egress` (`k8s/devops/networkpolicy.yaml:77-86`, namespace `llm`, TCP 6333) and by `networkpolicy-rag-ingest.yaml:27` for the ingest pods. Loki is reachable only from a pod that a policy selects for it, by `grade-check-loki-egress` (`k8s/devops/networkpolicy-grade-check.yaml:15-22`). Prometheus is reachable from one pod, by `openrouter-reconcile-egress` (`k8s/devops/networkpolicy-openrouter-reconcile.yaml:16-23`, namespace `monitoring`, TCP 9090), whose selector is the label `app.kubernetes.io/name: openrouter-reconcile` of CronJob `openrouter-reconcile`. Grafana and Argo CD are reachable from no Job pod: the rules to namespace `monitoring` on TCP 80 and 3000 and to namespace `argocd` on TCP 80 and 443 are the egress rules of `mcp-server-egress` (`k8s/devops/mcp-server/networkpolicy.yaml:56-73`), which select the pod of Deployment `mcp-server`, and `roadmap-service-ingress` admits namespace `monitoring` on TCP 8001 to the Service pod alone. A repository checkout is reachable from one Job pod: only `k8s/devops/roadmap-service/cronjob-planner-run.yaml:118-121` and `k8s/devops/roadmap-service/deployment.yaml:226` mount a claim, and the planner run Job mounts `roadmap-service-home` at `/repo` read only.
- Not checked, because it lives outside this repository: the ingress policy of namespace `logging` and the state of the live cluster on 2026-12-04. The issue gives both from `kubectl get netpol -n logging` and `kubectl get cm -n devops`.

## Existing Tool Considered

Kubernetes supplies the whole mechanism, and the repository already uses each part of it: a ConfigMap key that the settings loader reads, a `ValidatingAdmissionPolicy` in standard CEL, and the NetworkPolicies of the product base. The alternatives check of 2026-12-04 in the issue gives the verdict `none` with no tool: the searches found only the policy engines Kyverno and Gatekeeper and Loki itself, and none of them supplies the ConfigMap key, the label rule or the document text. This change builds no code, so it costs 0 tokens and 0 minutes to build, keep and fix. It deletes no internal code.
