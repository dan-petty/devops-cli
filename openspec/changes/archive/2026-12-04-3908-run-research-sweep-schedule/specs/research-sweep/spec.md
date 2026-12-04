## ADDED Requirements

### Requirement: Candidate limit for one run
The sweep SHALL file at most `research.max_candidates_per_sweep` candidates in one run, with default 10, prioritizing critical findings before high findings and then by advisory id, and SHALL leave the other actionable findings for the next run with their number in the digest.

#### Scenario: More actionable findings than the limit
- **WHEN** `uv run pytest tests/research/test_sweep.py -k max_candidates` runs with 12 new actionable findings and the default setting
- **THEN** the test passes with 10 intake calls (critical before high, then by advisory id) and a digest line that gives 2 findings left, and the same test fails on the base revision

### Requirement: CronJob manifest joins the devops stack
The devops product base SHALL hold `k8s/devops/cronjob-research-sweep.yaml` (`CronJob` `research-sweep`, schedule `0 */6 * * *`, `concurrencyPolicy: Forbid`, no `suspend: true`), listed in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`).

#### Scenario: Hooks, kustomize, and deploy-stack validate the CronJob
- **WHEN** `uv run pre-commit run kubeconform --files k8s/devops/cronjob-research-sweep.yaml`, `uv run pre-commit run kube-linter --files k8s/devops/cronjob-research-sweep.yaml`, `uv run devops kustomize build k8s/devops`, and `uv run devops k8s deploy-stack --stack devops --dry-run` run on the branch
- **THEN** both hooks exit 0, `kustomize build` renders `CronJob` `research-sweep` with schedule `0 */6 * * *` and `concurrencyPolicy: Forbid` without `suspend: true`, and `deploy-stack --dry-run` lists `cronjob-research-sweep.yaml`

### Requirement: CronJob pod runs confirmed sweep with scoped Secret keys
The `research-sweep` pod MUST clone `dan-petty/devops-cli` into `/work/repos` via an init container, run `devops research sweep --root /work/repos/dan-petty/devops-cli --confirm`, set `OTEL_SERVICE_NAME=research-sweep`, and read `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` via `secretKeyRef` without `envFrom` or `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK`.

#### Scenario: Kustomize build shows pod command, telemetry name, and Secret keys
- **WHEN** `uv run devops kustomize build k8s/devops` runs on the branch
- **THEN** the output holds `--root /work/repos/dan-petty/devops-cli --confirm`, the `repos clone` init container, the `work` `emptyDir`, `OTEL_SERVICE_NAME` set to `research-sweep`, and both `secretKeyRef` keys without `envFrom` or `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK`

### Requirement: Alert when the research sweep schedule stopped
The rule `ResearchSweepNotRunning` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL fire at severity `warning` when `devops_cli_research_open_findings{job="research-sweep"}` had a sample in the last 7 days and none in the last day, and SHALL stay quiet before the first run or when a sample is within 1 day.

#### Scenario: Promtool verifies firing and quiet states
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k "research or promtool"` runs the cases in `tests/fixtures/prometheus_rules/research_tests.yaml`
- **THEN** `ResearchSweepNotRunning` fires at severity `warning` when the sample is two days old and stays quiet when a sample is one hour old or absent
