# Tasks

## 1. Placeholder Tokenization

Kind: behavior.

- [x] 1.1 Write failing tests for spaced angle-bracket placeholders and nested `k8s/README.md` checks in `tests/docs/test_docs_knowledge_base_argv.py`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_knowledge_base_argv.py`
- [x] 1.2 Preserve unquoted `<...>` placeholders containing whitespace in `src/devops_cli/docs/markdown_argv_collector.py`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_knowledge_base_argv.py`

## 2. Quality Gates

Kind: other.

- [x] 2.1 Validate OpenSpec and repository docs checks
  - Verification: `$ uv run devops openspec check && uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
