# Tasks

## 1. Candidate cap in research sweep

Kind: behavior.

- [x] 1.1 Add failing tests in `tests/research/test_sweep.py` for `max_candidates` ordering, cap enforcement, deferred count in `SweepReport` and `digest_lines`, and `research.max_candidates_per_sweep` default wiring.
  - Verification: `$ uv run pytest tests/research/test_sweep.py -k max_candidates`
- [x] 1.2 Add `DEFAULT_RESEARCH_MAX_CANDIDATES_PER_SWEEP` (`src/devops_cli/config/defaults.py`), `ResearchConfig.max_candidates_per_sweep` (`src/devops_cli/config/settings.py`), `_VARIABLES_AFTER` entry (`tests/security/test_config_declarations.py`), `SweepReport.deferred` (`src/devops_cli/research/models.py`), `sweep_deferred` message (`src/devops_cli/lang/en/messages.py`), and bounded sorted selection in `run_sweep` (`src/devops_cli/research/sweep.py`) and `sweep` command (`src/devops_cli/commands/research.py`).
  - Verification: `$ uv run pytest tests/research/test_sweep.py tests/security/test_config_declarations.py`

## 2. CronJob manifest and stack registration

Kind: other.

- [x] 2.1 Add `k8s/devops/cronjob-research-sweep.yaml`, register it in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`).
  - Verification: `$ uv run pre-commit run kubeconform --files k8s/devops/cronjob-research-sweep.yaml && uv run pre-commit run kube-linter --files k8s/devops/cronjob-research-sweep.yaml && uv run devops k8s deploy-stack --stack devops --dry-run`

## 3. Alert rule and promtool cases

Kind: other.

- [x] 3.1 Add `ResearchSweepNotRunning` to `k8s/devops/monitoring/prometheus-rules-values.yaml`, add unit test cases to `tests/fixtures/prometheus_rules/research_tests.yaml`, and add `(RESEARCH_GROUP, RESEARCH_RULE_TESTS)` to `PROMTOOL_UNIT_TESTS` in `tests/prometheus/test_k8s_monitoring_alerting.py`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k "research or promtool"`

## 4. Documents

Kind: documents.

- [x] 4.1 Update `k8s/README.md` with `cronjob-research-sweep.yaml` and `ResearchSweepNotRunning`, and regenerate configuration/env docs with `uv run devops docs generate`.
  - Verification: `$ uv run devops docs generate --check && uv run devops ci docs`

## Workflow follow-up

- #6569 adds Qdrant and Valkey keys to the `research-sweep` CronJob for the sweep judge.
- Pending a person: confirm `k8s/README.md` names `research-sweep`, `cronjob-research-sweep.yaml`, `0 */6 * * *`, and `ResearchSweepNotRunning`, and run `uv run devops kustomize diff k8s/devops`, `uv run devops k8s deploy-stack --stack devops`, and a manual job `kubectl -n devops create job --from=cronjob/research-sweep research-sweep-manual` after merge to record request count, duration, and findings count.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
