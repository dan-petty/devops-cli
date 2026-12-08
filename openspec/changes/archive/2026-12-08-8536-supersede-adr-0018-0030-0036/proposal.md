# Proposal: #8536

## Why
ADR 0018, ADR 0030, and ADR 0036 contradict the current implementation of roadmap agent containers, stage phase checks, and planner run tooling (`#4098`, `#3700`, `#6814`, `#8280`, `#8249`, `#8356`), leaving no single accepted record matching the code in force.

## What Changes
- Add accepted ADR `docs/adr/0061-agent-containers-hold-no-github-credential.md` superseding ADRs 0018, 0030, and 0036.
- Set ADRs 0018, 0030, and 0036 to `status: superseded` with `superseded-by: ["0061"]` without altering their bodies.
- Record the owner-accepted shell risk exception for the `agent` container in `SECURITY.md` with `Reviewed` set to `2026-12-18`.
- Delete unused `src/devops_cli/roadmap/run_output.py`, `tests/roadmap/test_roadmap_run_output.py`, its `tests/module_durations.json` entry, and retire the `roadmap-run-output` spec.
- Move live citations from ADRs 0018, 0030, and 0036 to ADR 0061 across `src/`, `tests/`, `docs/`, `k8s/`, `SECURITY.md`, and `openspec/specs/`.
- Update the `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` count/token comment in `src/devops_cli/config/constants.py` and regenerate `docs/adr/README.md`.

## Capabilities
### Removed Capabilities
- `roadmap-run-output`: Retire the unused planner run output cap/masking spec alongside `src/devops_cli/roadmap/run_output.py`.

### Modified Capabilities
- `roadmap-alternatives/verdicts`: Update scenario citations from ADR 0018 to ADR 0061.
- `roadmap-alternatives/inventory`: Update scenario citation from ADR 0018 to ADR 0061.
- `github-app-identity`: Remove obsolete ADR 0030 sentence check requirement.

## Impact
- Docs, ADRs, comments, OpenSpec specs, and removal of dead module `src/devops_cli/roadmap/run_output.py`. Zero runtime behavior changes.

## Feasibility
Confirmed all citations across `src/`, `tests/`, `k8s/`, `docs/`, `SECURITY.md`, and `openspec/specs/`, verified `#8433` is `CLOSED`, and confirmed `PLANNER_TEMPLATE` stays intact for `#5243`.

## Existing Tool Considered
MADR 4 (`docs/adr/README.md`) and OpenSpec `retire_capabilities: true` (`docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md`). No new custom tool is required.
