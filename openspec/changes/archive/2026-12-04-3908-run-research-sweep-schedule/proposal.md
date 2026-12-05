# Proposal: #3908

## Why

`devops research sweep` runs only by hand (#3908). Advisories and releases change every day, so a manual run finds them late, and Prometheus receives no fresh `devops_cli_research_open_findings` samples for `ResearchCriticalFindings`.

## What Changes

- Add `k8s/devops/cronjob-research-sweep.yaml` (`CronJob` `research-sweep`, schedule `0 */6 * * *`, `concurrencyPolicy: Forbid`) using `ghcr.io/dan-petty/devops-cli/service:set-by-environment`, an init container that clones `dan-petty/devops-cli` into `/work/repos`, and `secretKeyRef` for `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` without `envFrom` or `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK`.
- Register `cronjob-research-sweep.yaml` in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`).
- Add `research.max_candidates_per_sweep` (`DEFAULT_RESEARCH_MAX_CANDIDATES_PER_SWEEP = 10`, `ge=1`) in `ResearchConfig` (`src/devops_cli/config/settings.py`), wire it from `devops research sweep` to `run_sweep`, file critical findings before high findings and then by advisory id, and report deferred findings in `SweepReport` and `digest_lines`.
- Add alert `ResearchSweepNotRunning` to the `research` group in `k8s/devops/monitoring/prometheus-rules-values.yaml`, add promtool unit test cases to `tests/fixtures/prometheus_rules/research_tests.yaml`, and add `(RESEARCH_GROUP, RESEARCH_RULE_TESTS)` to `PROMTOOL_UNIT_TESTS` in `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Document the CronJob and alert in `k8s/README.md` and regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.
- The change alters observable CLI configuration, sweep output, manifest set, and alert rules, so it includes a delta in `specs/research-sweep/spec.md`.
- The change fits one pull request.

## Capabilities

- `research-sweep`: scheduled `research-sweep` CronJob, `ResearchSweepNotRunning` alert, and `research.max_candidates_per_sweep` candidate cap.

## Impact

- `k8s/devops/cronjob-research-sweep.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/README.md`.
- `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/research/models.py`, `src/devops_cli/research/sweep.py`, `src/devops_cli/commands/research.py`, `src/devops_cli/commands/k8s/stack_lifecycle.py`, `src/devops_cli/lang/en/messages.py`.
- `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.
- `tests/research/test_sweep.py`, `tests/fixtures/prometheus_rules/research_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/security/test_config_declarations.py`.

## Feasibility

- `k8s/devops/cronjob-repos-drift.yaml`, `k8s/devops/kustomization.yaml`, and `PRODUCT_MANIFESTS_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py:330`) establish the CronJob manifest and stack registration pattern.
- `devops repos clone <url> --base-dir /work/repos` clones into `<base-dir>/<org>/<name>`, placing `dan-petty/devops-cli` at `/work/repos/dan-petty/devops-cli` (`src/devops_cli/commands/repos.py:267-278`).
- `ResearchConfig` (`src/devops_cli/config/settings.py:2572`) holds `max_requests_per_sweep`, and `run_sweep` (`src/devops_cli/research/sweep.py:250`) calls `intake_candidate` for each unfiled actionable finding.
- `k8s/devops/monitoring/prometheus-rules-values.yaml:510` holds the `research` rule group and `tests/fixtures/prometheus_rules/research_tests.yaml` holds its promtool test cases.

## Existing Tool Considered

The Kubernetes CronJob controller and Prometheus alerting rules, both already in use, run the scheduled job and evaluate the missed-sweep alert without adding a dependency or custom scheduler. No internal code is deleted.
