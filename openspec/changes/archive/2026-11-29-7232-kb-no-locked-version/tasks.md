# Tasks

## 1. Matcher and Front-Matter Schema

- [x] 1.1 Add failing tests for version-free `applies_to`, locked-inventory presence, floor matching/drift, and scanning bundled pages in `tests/ai/test_kb.py`
  - Verification: `$ uv run devops ci test tests/ai/test_kb.py`
- [x] 1.2 Update `_is_valid_spec_syntax`, `_match_tool_spec`, `_match_package_spec`, and `_match_k8s_spec` in `src/devops_cli/ai/kb.py`
  - Verification: `$ uv run devops ci test tests/ai/test_kb.py tests/review/test_kb_manuals_metadata.py`

## 2. Knowledge Base Pages

- [x] 2.1 Remove exact minor pins from all bundled KB pages under `src/devops_cli/ai/knowledge_base/` and update `devops_cli/libraries/packaging.md`
  - Verification: `$ uv run devops ci --only lint,typecheck,docs,openspec`
