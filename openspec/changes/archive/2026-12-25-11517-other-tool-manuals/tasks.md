# Tasks

## 1. Manuals
Kind: other.

- [x] 1.1 Write the test that reads the manuals, and see it fail on the old text
  - Verification: `$ uv run pytest -n 4 --no-cov tests/docs/test_docs_tool_manual_values.py`
- [x] 1.2 Name the program `kube-linter` in the Kustomize manual
  - Verification: `$ ! git grep -n "kubelinter" -- src/devops_cli/ai/knowledge_base/it_domains/tools/kustomize.md`
- [x] 1.3 Name the source of each value and remove the copy
  - Verification: `$ ! git grep -nE -e "3\.14" -e "tool\.bandit" -e ">=0\.110\.0" -- src/devops_cli/ai/knowledge_base/it_domains/tools/docker.md src/devops_cli/ai/knowledge_base/it_domains/tools/bandit.md src/devops_cli/ai/knowledge_base/it_domains/tools/actionlint.md src/devops_cli/ai/knowledge_base/it_domains/tools/ruff_mypy_pytest.md src/devops_cli/ai/knowledge_base/it_domains/tools/fastapi_uvicorn.md`
- [x] 1.4 Check the form of the Markdown
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 1.5 Check the links and the generated documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- #11321 owns the lines with `py314` and `-n auto` in `ruff_mypy_pytest.md`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
