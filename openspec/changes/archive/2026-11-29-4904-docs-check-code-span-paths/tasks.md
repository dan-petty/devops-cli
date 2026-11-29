# Tasks

## 1. Behavior

- [x] 1.1 Add failing offline tests for `check_documented_paths` and `docs/HOMELAB_REPO_SWITCH.md` `record` classification (`tests/docs/test_docs_path_collector.py`, `tests/docs/test_docs_inventory.py`)
  - Verification: `$ uv run pytest --cov-fail-under=0 tests/docs/test_docs_path_collector.py tests/docs/test_docs_inventory.py`
- [x] 1.2 Classify `docs/HOMELAB_REPO_SWITCH.md` as `record`, implement `src/devops_cli/docs/path_collector.py`, wire `check_documented_paths` into `src/devops_cli/docs/generator.py`, and remove `test_the_test_rules_name_only_test_files_that_exist` in `tests/invariants/test_agents_md.py`
  - Verification: `$ uv run pytest --cov-fail-under=0 tests/docs/ tests/invariants/test_agents_md.py`

## 2. Documents

- [x] 2.1 Fix stale and external `k8s/` / shortened package code-span paths across hand-written docs (`ARCHITECTURE.md`, `docs/CLUSTER.md`, `docs/DASHBOARD_TABS_AUDIT.md`, `docs/DESIGN.md`, `docs/SERVICE_PATTERNS.md`, `docs/TESTING.md`, `docs/roadmap/stage.md`, `k8s/README.md`, `src/devops_cli/ai/knowledge_base/devops_cli/libraries/kubernetes.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/infrastructure_provisioning.md`), document the code-span path rule in `CONTRIBUTING.md` and `docs/ROUTINE_TASKS.md`, and verify `uv run devops docs check` and `uv run devops ci --check --only lint,format,typecheck,docs,openspec,constructs,test-tree`
  - Verification: `$ uv run devops docs check && uv run devops ci --check --only lint,format,typecheck,docs,openspec`
