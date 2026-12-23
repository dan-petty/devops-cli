# Proposal: #11220

## Why
The refine Job of the Service did no refine work from v0.415.0 on, so no issue became Ready. #11042 split the unit into five phases, but the command gave each phase a placeholder: no model call, always "not ready", and no write. Each Job ended as Succeeded.

## What Changes
- WorkflowTemplate `roadmap-refine` runs `devops roadmap refine --job-item --confirm` in one container again, which calls the refine engine.
- The placeholder phases, their options `--phase` and `--work` and their module go away.
- A test runs the commands of the WorkflowTemplate and needs a model call and a Ready item.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `roadmap-refine-pods`: a new requirement for the commands of the template.
- `roadmap-refine-phases`: removed, because no phase did its work. #10265 is open for the phases.

## Impact
- `k8s/devops/workflowtemplate-roadmap-refine.yaml`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/roadmap/refine/refine_phases.py`
- `docs/roadmap/jobs.md`, `docs/commands/roadmap.md`
