# Proposal: #9248

## Why
Issue #9248 reports that the Renovate update of `fastmcp` from `4.2.5` to `4.2.8` fails every check that runs `uv sync --locked`. `pydantic-ai-slim` `2.80.0`, the latest release, caps `fastmcp-slim[client]` below `4.2.6`, and `fastmcp` `4.2.8` needs `fastmcp-slim[client]==4.2.8`. `uv` finds no solution, so Renovate cannot refresh `uv.lock` (status `renovate/artifacts`: "Artifact file update failure"). The rule of `.github/renovate.json` skips `4.2.6` and `4.2.7` only (#8849).

## What Changes
- `.github/renovate.json` skips `fastmcp` and `fastmcp-slim` `4.2.8` in addition to `4.2.6` and `4.2.7` (`allowedVersions: "!=4.2.6, !=4.2.7, !=4.2.8"`), and the description names `pydantic-ai-slim` `2.80.0` as the cap.
- `pyproject.toml` and `uv.lock` stay unchanged.

## Capabilities
No capability changes. The requirement "The Renovate config moves pydantic-ai and fastmcp together and skips a release that no lock can hold" of `renovate-service` already says that a skip rule names each skipped release with `!=<version>` clauses.

## Impact
Renovate pull request #9241 closes, and Renovate opens no more pull requests for `fastmcp` `4.2.8`. When a `pydantic-ai-slim` release lifts the cap, later `fastmcp` releases stay candidates with no range to remove. A release above `4.2.8` that the cap still forbids needs one more `!=` clause.

## Feasibility
- `uv lock` on `main` with `fastmcp==4.2.8` exits `2`: "pydantic-ai>=2.80.0 depends on fastmcp-slim[client]>=3.3.0,<4.2.6 ... fastmcp>=4.2.8 depends on fastmcp-slim[client]==4.2.8 ... your project's requirements are unsatisfiable".
- PyPI metadata: `pydantic-ai-slim` `2.80.0` is the latest release and declares `fastmcp-slim[client]<4.2.6,>=3.3.0; extra == "mcp"`.
- `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json` exits `0` with the new rule.
- `uv lock --check` exits `0` on this branch.

## Existing Tool Considered
Renovate `allowedVersions` with `!=<version>` specifiers covers the need with no new code, as in #8849.
