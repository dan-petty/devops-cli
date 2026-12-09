# Tasks

## 1. Behavior

- [x] 1.1 Show that a patch pin that the image lacks stops uv
  - Verification: `$ UV_PYTHON_DOWNLOADS=never uv python find 3.15.99` exits 1 with "No interpreter found"
- [x] 1.2 Pin `.python-version` to the minor `3.15`
  - Verification: `$ UV_PYTHON_DOWNLOADS=never uv python find 3.15` exits 0

## 2. Documents

- [x] 2.1 Change the requirement of `roadmap-implement-runner` by a delta
  - Verification: `$ uv run devops openspec validate 9231-python-version-minor`
