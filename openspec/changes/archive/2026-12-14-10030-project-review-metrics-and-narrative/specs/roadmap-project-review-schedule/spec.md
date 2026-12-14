## MODIFIED Requirements

### Requirement: Due scan bound
The due selector SHALL start its scan at the earliest ISO Monday at or after the older of `lookback_days` (default 30 days) before `now` and the oldest window index entry, and SHALL start at the earliest ISO Monday at or after `lookback_days` before `now` when the index has no entry so every week selected from a fresh or recent index starts within telemetry retention.

#### Scenario: No entry or an entry inside 30 days
- **WHEN** a test gives the window index no entry, and a second test gives one entry 10 days before `now`, both with a fixed `now`
- **THEN** both tests return each complete ISO week starting at or after 30 days before `now` that has no entry, oldest first

### Requirement: Project review WorkflowTemplate and CronWorkflow
`k8s/devops/` SHALL declare WorkflowTemplate `project-review` (`activeDeadlineSeconds: 1800`, `podGC`, `ttlStrategy`, mutex `project-review`, Service image, `devops-cli` and `object-store-devops` credentials, `DEVOPS_CLI_STORE_S3_ENDPOINT`, `DEVOPS_CLI_PROMETHEUS_URL` on both templates, `automountServiceAccountToken: false`, `window` and `repo` parameters) and CronWorkflow `project-review` (`7 * * * *` UTC, `Forbid`), listed in `k8s/devops/kustomization.yaml`.

#### Scenario: WorkflowTemplate and CronWorkflow validate
- **WHEN** `argo-lint`, `kube-linter`, and `kubeconform` run on `k8s/devops`
- **THEN** all checks exit 0 and both `due-review` and `version-review` set `DEVOPS_CLI_PROMETHEUS_URL`

## ADDED Requirements

### Requirement: Review run invokes narrative generation when AI is configured
`run_review()` SHALL call `generate_review_narrative()` and attach the returned `ReviewNarrative` to `ReviewData.narrative` whenever an AI gateway URL, explicit API base URL, or non-Ollama provider API key is configured for `project_review`, and SHALL skip model calls when unconfigured or degrade cleanly to `None` on `ConfigurationError`.

#### Scenario: Configured gateway populates narrative while unconfigured default skips
- **WHEN** `run_review()` runs with unconfigured default AI settings, and again with `ai.provider: gateway` and `ai.gateway_url` set
- **THEN** the unconfigured run leaves `narrative` as `None` without network requests and the configured run attaches the generated `ReviewNarrative`
