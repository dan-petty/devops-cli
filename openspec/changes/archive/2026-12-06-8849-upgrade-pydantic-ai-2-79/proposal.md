# Proposal: #8849

## Why
Issue #8849 requests upgrading `pydantic-ai` to the latest release (`2.79.0`) and pinning `fastmcp` to a compatible version. `pydantic-ai-slim` `2.79.0` requires `fastmcp-slim[client]<4.2.6,>=3.3.0`, which is incompatible with `fastmcp==4.2.7` on `main`.

## What Changes
- `pyproject.toml` upgrades `pydantic-ai[spec]` from `2.77.0` to `2.79.0` and `pydantic-ai-harness[coder]` from `0.77.0` to `0.79.0`, and pins `fastmcp==4.2.5`.
- `uv.lock` updates `pydantic-ai`, `pydantic-ai-slim`, `pydantic-ai-harness`, `pydantic-evals`, `pydantic-graph`, `fastmcp`, `fastmcp-slim`, and adds `authlib==1.9.11`.
- `.github/renovate.json` replaces the `pydantic-ai` / `pydantic-ai-harness` `2.78.0` / `2.79.0` skips with `allowedVersions: "!=4.2.6, !=4.2.7"` on `fastmcp` and `fastmcp-slim` so Renovate does not reopen an unresolvable `fastmcp` `4.2.7` PR while keeping `4.2.8`+ eligible once `pydantic-ai` lifts `<4.2.6`.

## Capabilities
- None (`skip_specs: true`; existing `renovate-service` requirement already covers `!=<version>` skips and `uv lock --check`).

## Impact
The repository runs on `pydantic-ai==2.79.0`, `pydantic-ai-harness==0.79.0`, and `fastmcp==4.2.5`, with `uv lock --check`, `uv audit`, `mypy --strict src`, and tests passing.

## Feasibility
- PyPI metadata: `pydantic-ai-slim` `2.79.0` requires `fastmcp-slim[client]<4.2.6,>=3.3.0`; `fastmcp` `4.2.5` is the newest release satisfying `fastmcp-slim<4.2.6`.
- `uv lock` resolves `277` packages with exit code `0`, and `uv run pre-commit run uv-audit --hook-stage manual --all-files` exits `0`.
- `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json` exits `0`.
- Fit: one pull request.

## Existing Tool Considered
Uses `uv lock`, `uv audit`, and Renovate `allowedVersions` with `!=<version>` clauses. No new code or tool is needed.
