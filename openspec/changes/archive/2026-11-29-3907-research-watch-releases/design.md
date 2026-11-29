# Design

## Decisions
- **Reuse `public_api_client` + `read_json` for `EndOfLifeClient`**: Follows `KevClient` pattern (`public_api_client`, `EgressLevel.PUBLIC`, no redirects, explicit `DEFAULT_RESEARCH_EOL_MAX_RESPONSE_BYTES` byte cap, `devops-cli/<version>` User-Agent) sending GET requests only to `https://endoflife.date/api/v1/products/{product}`.
- **Renovate JSON report consumption**: Parses standard Renovate `packageFiles` (or top-level `repositories.*.packageFiles` / `dependencies` list) from `--report` (default `.data/renovate-report.json`), extracting dependency name, current version, target new version, release-notes URL (empty when absent), and `behind` status without fetching GitHub/PyPI/Helm feeds directly. Missing default `.data/renovate-report.json` yields empty Renovate rows; missing explicit `--report` fails with `InventoryError`.
- **Watch list `eol` product mapping & no-request cap**: `WatchEntry` and `PinEntry` accept optional `eol` (`str`, `min_length=1`) while keeping `extra="forbid"`. Components lacking an `eol` product are recorded with status `"no source"` without issuing HTTP calls. Distinct `eol` products are cached within a run and capped strictly by `research.max_requests_per_sweep` (`ResearchConfig`), recording `requests_made`, `request_limit`, and `limit_reached` in `ReleaseReport`.
- **End-of-life actionability in `sweep`**: `is_actionable(finding, eol_components=...)` treats findings matching an EOL component in `ReleaseReport` as actionable regardless of severity so intake files one candidate and `devops_cli_research_open_findings` includes it.

## Rejected alternatives
- **Adding new release collectors (GitHub `releases.atom`, PyPI JSON, Helm index)**: Rejected per 2026-11-11 scope alignment because Renovate JSON report already tracks upstream versions and release notes.
- **Adding store kinds (`release`, `eol`)**: Keeps `devops research releases` stateless (`--json` / `--format yaml` / table), matching `devops research advisories`.
- **Modifying `openspec/specs/public-api-egress/spec.md` before owner sign-off**: Kept as explicit post-merge owner action matching `#3907` requirements, while runtime `EndOfLifeClient` still dials strictly at `PUBLIC` egress level via `public_api_client`.
