# Design

## Decisions
- Extend the exact-version `allowedVersions` skip lists in `.github/renovate.json` to `"!=2.78.0, !=2.79.0"` for `pydantic-ai` and `pydantic-ai-slim`, and `"!=0.78.0, !=0.79.0"` for `pydantic-ai-harness`. Each release that conflicts with `fastmcp==4.2.7` is excluded by exact version while keeping all later releases (`2.79.1`, `2.80.0`, etc.) eligible automatically.
- Update the `renovate-service` requirement to allow comma-separated `!=<version>` clauses in `allowedVersions`, matching Renovate `pep440` behavior and keeping one `allowedVersions` rule per package group instead of adding duplicate rules that would overwrite each other.
- Leave `pyproject.toml` and `uv.lock` on `main` unchanged (`pydantic-ai==2.77.0`, `pydantic-ai-harness==0.77.0`, `fastmcp==4.2.7`).

## Rejected alternatives
- Downgrade `fastmcp` from `4.2.7` to `4.2.5` to satisfy `pydantic-ai-slim` `2.79.0`'s `<4.2.6` cap. Rejected per the prior decision in `openspec/changes/archive/2026-12-03-6367-renovate-pydantic-ai-hold/design.md:11` and `CONTRIBUTING.md` ("Dependency Versions"): `fastmcp` `4.2.7` is pinned on `main` and contains bug/security fixes (such as OAuthProxy refresh token race and URI resolution fixes), so rolling the runtime dependency back two releases for an upstream cap is undesirable.
- Pin a range cap such as `<2.78.0` for `pydantic-ai` and `<0.78.0` for `pydantic-ai-harness`. Rejected per `openspec/changes/archive/2026-12-03-6367-renovate-pydantic-ai-hold/design.md:10` and `openspec/specs/renovate-service/spec.md:46`: a range cap blocks all future releases (`2.79.1`, `2.80.0`, etc.) until a person edits `.github/renovate.json` again.
- Add a second `packageRules` entry with `"allowedVersions": "!=2.79.0"` instead of a comma-separated specifier. Rejected because Renovate's `packageRules` merge overwrites `allowedVersions` when a later matching rule sets the same key, which would un-skip `2.78.0`; verified against Renovate `44.239.2` `pep440.matches` that `"!=2.78.0, !=2.79.0"` evaluates both exclusions (`false` for `2.78.0` and `2.79.0`, `true` for `2.77.0`, `2.78.1`, `2.79.1`, `2.80.0`).
