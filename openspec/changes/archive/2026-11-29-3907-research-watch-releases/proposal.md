# Proposal: #3907

## Why
`devops research` checks vulnerability advisories via OSV, GitHub Advisories, and CISA KEV, but it has no release or end-of-life report for pinned components. Renovate now runs from `dan-petty/homelab` and writes a JSON report of current vs newer versions and release-notes links, while `endoflife.date` API v1 supplies cycle end-of-life dates.

## What Changes
- Extend `WatchEntry` (and `PinEntry`) in `src/devops_cli/research/watch.py` with an optional `eol` product identifier while preserving `extra="forbid"`.
- Add `DEFAULT_RESEARCH_MAX_REQUESTS_PER_SWEEP` (`defaults.py`) and `max_requests_per_sweep` (`ResearchConfig` in `settings.py`).
- Add `src/devops_cli/research/releases.py` implementing:
  - Renovate JSON report parsing (`.data/renovate-report.json` default or explicit `--report <path>`), producing typed rows with current version, new version, release-notes URL, and `behind` flag.
  - Read-only `endoflife.date` API v1 client (`public_api_client`, `endoflife.date` host only, byte-capped, no redirects) reading `eolFrom` / `isEol`, marking components without `eol` as `"no source"` (no request sent), and stopping at `max_requests_per_sweep` while recording request count and limit on the report.
- Add `devops research releases` (`--root`, `--report`, `--format`, `--json`, `--dry-run`) in `src/devops_cli/commands/research.py`.
- Update `src/devops_cli/research/sweep.py` (`is_actionable` and `run_sweep`) so components past their end-of-life date are treated as actionable findings regardless of severity.
- Register `EndOfLifeClient` / `endoflife.date` in `tests/http/test_http_egress.py` and `tests/security/test_vulnerability_lookup.py`, and regenerate docs (`docs/CLI_REFERENCE.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/MCP_TOOLS.md`). Post-merge owner step: record approval of `endoflife.date` in `openspec/specs/public-api-egress/spec.md`.

## Capabilities
- `research-releases`

## Impact
- `src/devops_cli/research/watch.py`, `models.py`, `releases.py`, `sweep.py`
- `src/devops_cli/config/defaults.py`, `settings.py`
- `src/devops_cli/commands/research.py`, `src/devops_cli/lang/en/help.py`, `messages.py`
- Generated docs (`docs/CLI_REFERENCE.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/MCP_TOOLS.md`)
- `tests/research/`, `tests/http/test_http_egress.py`, `tests/security/test_vulnerability_lookup.py`

## Feasibility
Confirmed against `src/devops_cli/research/watch.py`, `models.py`, `sweep.py`, `kev.py`, `src/devops_cli/http/public_api.py`, `src/devops_cli/config/settings.py`, and `src/devops_cli/commands/research.py`.

## Existing Tool Considered
Renovate (`renovatebot/renovate`, `in-use` per `#3907` alternatives check) detects newer releases and exposes a JSON report; this change consumes that report and adds the read-only `endoflife.date` API v1 collector (~12k tokens to build).
