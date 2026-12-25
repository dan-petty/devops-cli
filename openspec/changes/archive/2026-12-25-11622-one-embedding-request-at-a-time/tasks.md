# Tasks

## 1. The setting

- [x] 1.1 Set `ai.gateway_concurrency` from the JSON object of `DEVOPS_CLI_AI_GATEWAY_CONCURRENCY`, and refuse other text with the name of the setting.
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_config_field_validation.py -k gateway_concurrency`
- [x] 1.2 Set the variable in `k8s/devops/workflowtemplate-rag-ingest.yaml`, and read the limit from the settings that the pod loads.
  - Verification: `$ uv run pytest -q -n 0 tests/k8s/test_manifest_variables.py -k one_embedding_request`

## 2. The check

- [x] 2.1 Declare the credential `roadmap.state.brain_password`, and read it through the resolver.
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_brain_sync.py tests/roadmap/test_absent_repo_cleanup.py -k brain`
- [x] 2.2 Refuse a `DEVOPS_CLI_*` variable of a manifest that sets no setting and no credential.
  - Verification: `$ uv run pytest -q -n 0 tests/k8s/test_manifest_variables.py -k "each_variable or nothing_reads"`

## 3. Documents

- [x] 3.1 Generate `docs/ENV_VARS.md` and `docs/CONFIGURATION.md`.
  - Verification: `$ uv run devops docs check`
