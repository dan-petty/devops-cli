# Tasks

## 1. Use the workers

- [x] 1.1 Give Chrome the temporary folder of the worker
  - Verification: `$ uv run pytest tests/design/test_chrome_fixture.py -q`
- [x] 1.2 Remove `-n 0` from the target `test-browser`
  - Verification: `$ make test-browser`
