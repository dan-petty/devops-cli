# Tasks

## 1. Failing Tests and Oracles
Kind: behavior

- [x] 1.1 Add failing tests to `tests/docs/test_docs_path_collector.py` covering unknown `DEVOPS_CLI_*` env vars, unknown dotted setting keys in code spans and `config.yaml` fences (while skipping domains/filenames), unknown `--flag` options in table rows/prose clauses naming a `devops` command (while skipping prose flags without a command), placeholder/shell-var skips, and clean `REPO_ROOT` execution
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/docs/test_docs_path_collector.py`

## 2. Docs Check Rules and Document Fixes
Kind: behavior

- [x] 2.1 Add `CONST_DOCS_RUNTIME_ENV_VARS` and `CONST_DOCS_EXTERNAL_DOTTED_KEYS` in `src/devops_cli/config/constants.py`, implement `check_documented_env_vars`, `check_documented_settings`, and `check_documented_flags` in `src/devops_cli/docs/path_collector.py`, and invoke them from `DocGenerator.check_docs` (`src/devops_cli/docs/generator.py`)
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/docs/test_docs_path_collector.py tests/docs/test_docs.py`
- [x] 2.2 Fix remaining living findings in `docs/CLUSTER.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ai_code_review.md`, `k8s_stack_deployment.md`, and `it_domains/topics/cloud_native_kubernetes_and_gitops.md`, then verify `devops docs check` and static CI gates pass with zero findings
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops docs check && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,startup-imports`

Pending a person: review live config docs and merge pull request.
