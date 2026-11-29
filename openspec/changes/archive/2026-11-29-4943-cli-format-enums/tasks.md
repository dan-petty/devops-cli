# Tasks

## 1. Behavior

- [x] 1.1 Add failing invariant and CLI behavior tests in `tests/commands/test_format_choices.py`
  - Verification: `$ uv run pytest tests/commands/test_format_choices.py`
- [x] 1.2 Define `SerializationFormat` and shared CLI format enums in `src/devops_cli/output/serialization.py`, update all `--format` options across `src/devops_cli/commands/`, and update `HELP.options.format_type` in `src/devops_cli/lang/en/help.py`
  - Verification: `$ uv run pytest tests/commands/test_format_choices.py`
- [x] 1.3 Update invalid-format tests in `tests/commands/test_gh_cmd.py`, `tests/commands/test_pr_cmd.py`, `tests/docs/test_docs.py`, `tests/k8s/test_k8s_catalog.py`, `tests/security/test_aibom.py`, and `tests/security/test_sbom.py`
  - Verification: `$ uv run pytest tests/commands/test_gh_cmd.py tests/commands/test_pr_cmd.py tests/docs/test_docs.py tests/k8s/test_k8s_catalog.py tests/security/test_aibom.py tests/security/test_sbom.py tests/commands/test_format_choices.py`

## 2. Documents

- [x] 2.1 Regenerate CLI docs and MCP tool listing snapshot, archive the OpenSpec change, and verify CI gates pass
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs`
