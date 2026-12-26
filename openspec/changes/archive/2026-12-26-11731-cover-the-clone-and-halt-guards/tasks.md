# Tasks

## 1. Tests

- [x] 1.1 Cover the owner of a clone and the program on `PATH`.
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_devcontainer_clone_hooks.py`
- [x] 1.2 Cover the masked credential.
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_devcontainer_doctor.py`
- [x] 1.3 Cover an error of the first repository that refuses no identity.
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_roadmap_sweep_guards.py`
- [x] 1.4 Remove or widen each guard on a copy, and see its test fail.
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_devcontainer_clone_hooks.py tests/commands/test_devcontainer_doctor.py tests/commands/test_roadmap_sweep_guards.py`
