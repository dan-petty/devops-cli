# Tasks

## 1. Mark an order to ignore the text before it

Kind: code. Changes: `src/devops_cli/security/prompt_injection.py`, `tests/security/test_prompt_injection.py`.

- [x] 1.1 Write the tests for the orders, the sentences about rules and the line break, then widen the pattern of INJ004
  - Verification: `$ uv run pytest tests/security/test_prompt_injection.py` passes, and the tests of the new orders fail on the old pattern
- [x] 1.2 Count the lines of the repository that only the new pattern marks
  - Verification: `$ uv run devops scan injection .` lists them with INJ004
