# Proposal: #8841

## Why
Issue #8841 reports that the Renovate update for `pydantic-ai` `2.79.0` and `pydantic-ai-harness` `0.79.0` fails every CI check because `uv` finds no solution. `pydantic-ai-slim` `2.79.0` retains the `fastmcp-slim[client]<4.2.6,>=3.3.0` cap, while `pyproject.toml` on `main` pins `fastmcp==4.2.7` (which requires `fastmcp-slim[client]==4.2.7`). Because `.github/renovate.json` currently skips only `2.78.0` and `0.78.0`, Renovate keeps recreating this unresolvable `2.79.0` update with no `uv.lock`, and every job stops at `uv sync --locked`. The Dependency Dashboard (#6030) shows no other fault in this group.

## What Changes
- `.github/renovate.json` skips `pydantic-ai` and `pydantic-ai-slim` `2.79.0` in addition to `2.78.0` (`allowedVersions: "!=2.78.0, !=2.79.0"`), and skips `pydantic-ai-harness` `0.79.0` in addition to `0.78.0` (`allowedVersions: "!=0.78.0, !=0.79.0"`). Later releases (such as `2.79.1` or `2.80.0`) remain candidates.
- `pyproject.toml` and `uv.lock` stay unchanged on `main` (`pydantic-ai==2.77.0`, `pydantic-ai-harness==0.77.0`, and `fastmcp==4.2.7`).
- Modifies requirement `"The Renovate config moves pydantic-ai and fastmcp together and skips a release that no lock can hold"` in capability `renovate-service` so multiple skipped releases use comma-separated `!=<version>` clauses in `allowedVersions`.

## Capabilities
- Modified: `renovate-service` (one MODIFIED requirement).

## Impact
Renovate stops recreating the unresolvable `2.79.0` update while keeping `fastmcp==4.2.7` on `main`. When a `pydantic-ai` release lifts the `<4.2.6` cap on `fastmcp-slim`, Renovate proposes it automatically in the `pydantic-ai` group without manual edits to `.github/renovate.json`.

## Feasibility
- `uv lock --check` on the `2.79.0` update branch exits `1`: `"Because pydantic-ai-slim[mcp]>=2.79.0 depends on fastmcp-slim[client]>=3.3.0,<4.2.6 ... And because fastmcp>=4.2.7 depends on fastmcp-slim[client]==4.2.7 and your project depends on fastmcp==4.2.7, we can conclude that your project and pydantic-ai[spec]==2.79.0 are incompatible."`
- PyPI JSON metadata: `pydantic-ai-slim` `2.79.0` declares `fastmcp-slim[client]<4.2.6,>=3.3.0; extra == "mcp"` and `pydantic-ai-harness` `0.79.0` declares `pydantic-ai-slim==2.79.0`; `fastmcp` `4.2.7` declares `fastmcp-slim[client,server]==4.2.7`.
- Renovate `44.239.2` `pep440` versioning (`dist/modules/versioning/pep440/index.js`): `pep.matches(v, "!=2.78.0, !=2.79.0")` returns `false` for `2.78.0` and `2.79.0`, and `true` for `2.77.0`, `2.78.1`, `2.79.1`, and `2.80.0`.
- `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json` exits `0`.
- `uv lock --check` exits `0` on `main`.
- Fit: one pull request.

## Existing Tool Considered
Renovate `allowedVersions` with comma-separated PEP 440 `!=<version>` specifiers covers the need with no new code. No internal code exists to delete.
