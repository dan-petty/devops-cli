# Proposal: #5243

## Why
ADR 0005 (`docs/adr/0005-review-findings-come-from-tools-not-models.md`) describes a GPU-slot scheduler, a separate snapshot store, and a binary tools lock that no code builds, and states the removal of four `devops ai ingest` commands that `src/devops_cli/commands/ai_ingest.py` still defines. ADR 0031 added the runner-pod direct executor exception.

## What Changes
- Create `docs/adr/0053-review-findings-come-from-tools-sandbox-checked-facts.md` superseding ADR 0005, restating the rules and kept rejected options, naming ADR 0031 for the runner-pod sandbox exception, naming `load_matched_kb_manuals` for versioned knowledge-base facts, and keeping the `devops ai ingest` removal as a `deferred until` option.
- Mark ADR 0005 `status: superseded` (`superseded-by: ["0053"]`) with a `Superseded by` Status History entry.
- Add a `Status History` entry to ADR 0031 noting ADR 0053 supersedes ADR 0005.
- Move all ADR 0005 citations (`src/devops_cli/ai/agent_audit/grouping.py`, `ARCHITECTURE.md`, `docs/SELF_IMPROVEMENT.md`, `docs/ROADMAP_WORKFLOW.md`) to ADR 0053.
- Update the ADR token budget comment in `src/devops_cli/config/constants.py` and regenerate `docs/adr/README.md`.

## Capabilities
- None (`skip_specs: true`; ADR and documentation supersession only).

## Impact
- `docs/adr/`, `ARCHITECTURE.md`, `docs/SELF_IMPROVEMENT.md`, `docs/ROADMAP_WORKFLOW.md`, `src/devops_cli/ai/agent_audit/grouping.py`, `src/devops_cli/config/constants.py`.

## Feasibility
Confirmed against `origin/main` in `w-5243`: ADR 0052 is the latest record, all 4 ADR 0005 citations match the issue paths, and #8437 is already filed for the `devops ai ingest` count and removal.

## Existing Tool Considered
Uses MADR 4 (`docs/adr/README.md`) and `devops docs generate`. Zero new dependencies or runtime code (`0` tokens to maintain).
