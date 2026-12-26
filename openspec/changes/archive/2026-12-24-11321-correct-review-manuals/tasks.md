# Tasks

## 1. Manuals
Kind: other.

- [x] 1.1 Write the test that reads the manuals, and see it fail on the old text
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_review_manuals.py`
- [x] 1.2 Correct the old commands, rule names and behavior in the manuals
  - Verification: `$ ! git grep -n -e "kubelinter lint" -e "detect-helm -A" -e "B301-B303" -- src/devops_cli/ai/knowledge_base`
- [x] 1.3 Name `pyproject.toml` in place of its copied values
  - Verification: `$ ! git grep -n -e "py314" -e "loadscope" -- src/devops_cli/ai/knowledge_base`
- [x] 1.4 Check the form of the Markdown
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 1.5 Check the links and the generated documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- #11343 owns the audit of the other manuals of `it_domains/tools/`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
