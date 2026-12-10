# Tasks

## 1. Behavior

- [x] 1.1 Prove that the import of the hook module loads no generator
  - Verification: `$ uv run pytest tests/docs/test_docs_adr_path_history.py -k loads_no_generator`

## 2. Documents

- [x] 2.1 Record that the change `9305-adr-hook-import` holds the requirement
  - Verification: `$ uv run devops openspec validate --all --strict`
