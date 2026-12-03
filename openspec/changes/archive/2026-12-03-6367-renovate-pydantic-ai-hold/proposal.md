# Proposal: #6367

## Why
Renovate pull request #8173 raises pydantic-ai to 2.78.0 and fails each check, because `uv` finds no solution. `pydantic-ai-slim` 2.78.0 requires `fastmcp-slim<4.2.6`, and `pyproject.toml` pins `fastmcp==4.2.6`, the newest fastmcp. The pull request holds no `uv.lock`, so each job stops at `uv sync --locked`. The same pull request carries the safe updates of mutmut, openai and ty, so they wait too. The Dependency Dashboard (#6030) lists the pull request as open and shows no other fault.

Issue #6367 asked for the actionlint image of `ci.yml` to move to a fixed release. That work is done: the images take actionlint from the devtools image, and the pin is gone. One dead part remains. The Renovate rule for `kjanat/actionlint` matches no file any more.

## What Changes
- `.github/renovate.json` skips pydantic-ai and pydantic-ai-slim 2.78.0 and pydantic-ai-harness 0.78.0. The next release of each package is a candidate again.
- `.github/renovate.json` puts pydantic-ai, pydantic-ai-slim, pydantic-ai-harness and fastmcp in the group `pydantic-ai`. One pull request then moves a pydantic-ai cap and the fastmcp pin together.
- `.github/renovate.json` loses the rule for `kjanat/actionlint`.
- `pyproject.toml` and `uv.lock` stay as they are: `uv lock --check` passes with pydantic-ai 2.77.0 and fastmcp 4.2.6.
- The change adds a requirement to the capability `renovate-service`, because the Renovate config is observable. Its scenarios use the validator as proof.

## Capabilities
- Modified: `renovate-service` (one ADDED requirement).

## Impact
Renovate closes #8173 and opens a new python pull request with mutmut, openai and ty. The pydantic-ai update returns with the first release after 2.78.0, in the group `pydantic-ai`. Lifting the skip needs no edit when the next release is good. A release that keeps the cap fails the same way, and the group then holds the update until a release lifts the cap.

## Feasibility
- `uv lock` on a probe project with `fastmcp==4.2.6` and `pydantic-ai[spec]==2.78.0` fails: "fastmcp==4.2.6 and pydantic-ai>=2.78.0 are incompatible". With `pydantic-ai[spec]==2.77.0` it resolves.
- PyPI metadata: `pydantic-ai-slim` 2.77.0 requires `fastmcp-slim[client]<5`; 2.78.0 requires `<4.2.6`. `pydantic-ai-harness` 0.78.0 requires `pydantic-ai-slim==2.78.0`. fastmcp 4.2.6 is the newest fastmcp.
- Renovate 44.239.2 `pep440` versioning: `matches("2.78.0", "!=2.78.0")` is false; 2.77.0, 2.78.1 and 2.79.0 are true.
- `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json` exits 0 with the change.
- `git grep kjanat -- .github Dockerfile .devcontainer` finds only the dead rule. `ci.yml` takes actionlint from the devtools commands action.
- Fit: one pull request.

## Existing Tool Considered
Renovate `allowedVersions` and `groupName` cover the need: no new code. A fastmcp downgrade to 4.2.5 would also resolve, but it moves a runtime dependency back to satisfy a cap on a newer one. Lock file maintenance cannot fix a cap. The change deletes one dead Renovate rule.
