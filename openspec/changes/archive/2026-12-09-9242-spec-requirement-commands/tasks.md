# Tasks

## 1. Read every line of a spec

Kind: behavior. Reads: `src/devops_cli/docs/markdown_argv_collector.py`. Changes: `tests/docs/test_docs_knowledge_base_argv.py`, `src/devops_cli/docs/markdown_argv_collector.py`.

- [x] 1.1 A test for the purpose, a heading, a requirement line and a marked span fails first.
  - Verification: `$ uv run pytest tests/docs/test_docs_knowledge_base_argv.py -q`
- [x] 1.2 `collect_spec_references` reads every line of a spec.
  - Verification: `$ uv run pytest tests/docs -q -n 4`

## 2. Decide the findings of the specs

Kind: data. Changes: `openspec/specs/`.

- [x] 2.1 Each finding is a mark, a corrected command or a removed requirement, and the stage specs name no removed option.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 The spec of `docs-command-lines` says that every line is read.
  - Verification: `$ uv run devops openspec validate --all`
