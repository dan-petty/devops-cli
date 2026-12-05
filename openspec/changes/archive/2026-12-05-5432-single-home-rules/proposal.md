# Proposal: #5432

## Why
`AGENTS.md` states that each project rule has one canonical document. Earlier merges deduplicated the pull-request lifecycle link in `docs/SDLC.md`, linked `docs/TESTING.md` back to `CONTRIBUTING.md`, and removed the legacy stage prompt rule test (#7226, #8332), leaving only the private-data placeholder list in `openspec/config.yaml` duplicating `SECURITY.md` rule 8.

## What Changes
- Replace the restated private-data placeholder list in `openspec/config.yaml` (`context`) with a link to `SECURITY.md` rule 8.

## Capabilities
- None (`skip_specs: true`; documentation/config wording deduplication only).

## Impact
- `openspec/config.yaml`.

## Feasibility
Confirmed against `origin/main` in `w-5432`: `docs/TESTING.md:64` already links `(CONTRIBUTING.md, Fail-to-Pass Evidence)`, `CONTRIBUTING.md:181` links `#pull-request-life-cycle`, `test_roadmap_stage_prompt_rules.py` is absent, and `openspec/config.yaml:10` still restates `example.com, RFC 5737 addresses and roles such as <storage-node>`.

## Existing Tool Considered
Plain text edit verified with `pre-commit run openspec-validate --all-files` and `tests/invariants/test_agents_md.py`. Zero new tools or code (`0` tokens to maintain).
