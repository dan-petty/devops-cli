# Design

## Decisions

- Add `.gitleaks.toml` to the existing `COPY pyproject.toml README.md /tmp/devops-cli/` instruction in `.devcontainer/Dockerfile` line 55 (matching `Dockerfile` lines 54 and 130).
- Guard against recurrence in `tests/invariants/test_devcontainer_config.py` by checking every stage that copies both `pyproject.toml` and `src/` in `Dockerfile` and `.devcontainer/Dockerfile` against `[tool.hatch.build.targets.wheel.force-include]` and `.dockerignore`.

## Rejected alternatives

- Copying the entire repository root (`COPY . /tmp/devops-cli/`) in `.devcontainer/Dockerfile`: rejected because copying only `pyproject.toml`, `README.md`, `.gitleaks.toml`, and `src/` keeps BuildKit layer caching independent of unrelated docs/test edits (`.devcontainer/Dockerfile:52-56`).
