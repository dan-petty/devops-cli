# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test: the argv of the review child runs `review run --help` in its working folder and imports no module of that folder
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_due.py -k imports_nothing_from_its_clone`
- [x] 1.2 Start the review child with `sys.executable -P -m CONST_DEVOPS_CLI_ENTRY_MODULE`
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_due.py`

## 2. Documents

- [x] 2.1 Name `uv run python -P -m devops_cli.entry --help` in the knowledge base page of uv
  - Verification: `$ uv run devops docs check`
