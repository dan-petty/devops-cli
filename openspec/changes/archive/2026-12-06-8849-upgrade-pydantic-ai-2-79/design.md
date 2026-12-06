# Design

## Decisions
- Upgrade `pydantic-ai[spec]` to `2.79.0` and `pydantic-ai-harness[coder]` to `0.79.0`, and pin `fastmcp==4.2.5` (the latest `fastmcp` release compatible with `pydantic-ai-slim==2.79.0`'s `fastmcp-slim<4.2.6` requirement).
- Update `.github/renovate.json` to remove the `2.78.0` / `2.79.0` skips on `pydantic-ai`, `pydantic-ai-slim`, and `pydantic-ai-harness`, and instead skip `4.2.6` and `4.2.7` (`allowedVersions: "!=4.2.6, !=4.2.7"`) on `fastmcp` and `fastmcp-slim` so Renovate stops opening unresolvable `fastmcp` `4.2.7` updates until `4.2.8`+ or a future `pydantic-ai` release lifts `<4.2.6`.

## Rejected alternatives
- Leave `fastmcp==4.2.7` on `main` and hold `pydantic-ai` at `2.77.0`. Rejected because #8849 explicitly requests upgrading `pydantic-ai` to `2.79.0` with a compatible `fastmcp` pin.
- Pin `fastmcp` with `<4.2.6` in `.github/renovate.json`. Rejected per `openspec/specs/renovate-service/spec.md`: an open upper bound blocks future releases (`4.2.8`+), whereas `!=4.2.6, !=4.2.7` excludes only the two conflicting releases.
