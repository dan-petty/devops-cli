# Tasks

## 1. Resolve the commands of the scenario step lines

Kind: behavior. Reads: `src/devops_cli/docs/markdown_argv_collector.py`, `src/devops_cli/core/command_resolver.py`. Changes: `tests/docs/test_docs_knowledge_base_argv.py`, `src/devops_cli/docs/markdown_argv_collector.py`, `.pre-commit-config.yaml`.

- [x] 1.1 Tests for a removed command in a step line, a marked span, a requirement line and the repository fail first.
  - Verification: `$ uv run pytest tests/docs/test_docs_knowledge_base_argv.py -q`
- [x] 1.2 `collect_spec_scenario_references` and its call in `collect_documented_argv_references`, and the `files` pattern of the hook `docs-check`.
  - Verification: `$ uv run pytest tests/docs -q`

## 2. Decide the findings of the specs

Kind: data. Changes: `openspec/specs/`.

- [x] 2.1 Each of the 129 findings is a mark or a corrected command, and the stage specs lose the requirements of the removed options.
  - Verification: `$ uv run devops docs check`
