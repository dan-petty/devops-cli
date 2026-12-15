# Proposal: #10197

## Why

`Publish / Build DevContainer Image` in `.github/workflows/publish.yml` fails during `uv pip install --no-deps /tmp/devops-cli` with `FileNotFoundError: Forced include not found: /tmp/devops-cli/.gitleaks.toml` (#10197). Commit `c65862910` (#10163) added `".gitleaks.toml" = "devops_cli/data/gitleaks.toml"` under `[tool.hatch.build.targets.wheel.force-include]` in `pyproject.toml` and copied `.gitleaks.toml` in `Dockerfile`, but `.devcontainer/Dockerfile` omitted `.gitleaks.toml` from its `builder` stage.

## What Changes

- Copy `.gitleaks.toml` alongside `pyproject.toml` and `README.md` into `/tmp/devops-cli/` in the `builder` stage of `.devcontainer/Dockerfile`.
- Add invariant tests in `tests/invariants/test_devcontainer_config.py` that read `[tool.hatch.build.targets.wheel.force-include]` from `pyproject.toml` and verify `.dockerignore` allows each file and every package-building stage of `Dockerfile` and `.devcontainer/Dockerfile` copies it.
- This change fits in one pull request and sets `skip_specs: true` because it repairs a Dockerfile build input and adds an offline invariant test without changing CLI or service behavior.

## Capabilities

- No capability requirements added or modified (`skip_specs: true`).

## Impact

Unblocks `Publish / Build DevContainer Image`, `Upload Release Assets`, and downstream Renovate release detection for `devops-cli`.

## Feasibility

Reproduced from `Release` run `49598798229` (`FileNotFoundError: Forced include not found: /tmp/devops-cli/.gitleaks.toml`), verified failing invariant test before the edit (`tests/invariants/test_devcontainer_config.py`), and verified passing after the edit (`4 passed`).

## Existing Tool Considered

Hatchling's `force-include` and standard Python `tomllib` are used directly. No new dependency or runtime code is introduced.
