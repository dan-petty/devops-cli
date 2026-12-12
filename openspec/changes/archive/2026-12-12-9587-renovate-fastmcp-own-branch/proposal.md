# Proposal: #9587

## Why
Since #9574 a Python update that `uv` cannot lock opens no pull request. A group is one branch, so one unlockable member holds the whole group. The group `pydantic-ai` of `.github/renovate.json` holds `pydantic-ai`, `pydantic-ai-harness` and `fastmcp`. `fastmcp` 4.2.9 is unlockable, because `pydantic-ai-slim` 2.80.0 and 2.81.0 cap `fastmcp-slim` below 4.2.6. So the branch with `pydantic-ai` 2.81.0 and `pydantic-ai-harness` 0.81.0 opens no pull request, although these two lock alone.

## What Changes
- `.github/renovate.json`: the group `pydantic-ai` holds `pydantic-ai`, `pydantic-ai-slim` and `pydantic-ai-harness`. `fastmcp` leaves the group and has its own branch.
- The requirement "The Renovate config moves pydantic-ai and fastmcp together" of `renovate-service` is renamed and changed to match.
- `pyproject.toml` and `uv.lock` stay unchanged.

## Capabilities
Modified: one requirement of `renovate-service`.

## Impact
Renovate opens the pull request of `pydantic-ai` 2.81.0 and `pydantic-ai-harness` 0.81.0 on its next run. `fastmcp` 4.2.9 stays a branch with no pull request until a `pydantic-ai-slim` release lifts the cap, and then opens alone. If a later `pydantic-ai` release needs a `fastmcp-slim` above the pin and the `fastmcp` release needs that `pydantic-ai`, neither opens alone: add `fastmcp` to the group again for that one update, as the Dependency Dashboard shows both branches held.

## Feasibility
- `uv lock` on a copy of `main` with `pydantic-ai[spec]==2.81.0` and `pydantic-ai-harness[coder]==0.81.0` exits `0` ("Resolved 275 packages").
- The same copy with `fastmcp==4.2.9` added exits `1`: "your project's requirements are unsatisfiable".
- `renovate-config-validator --strict --no-global .github/renovate.json` (Renovate 44.239.2) exits `0`.

## Existing Tool Considered
Renovate `groupName` and `prCreation: "status-success"` (#9574). No new code: a group has no fallback to single updates.
