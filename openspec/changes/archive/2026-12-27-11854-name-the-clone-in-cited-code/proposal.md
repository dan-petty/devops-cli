# Proposal: #11854

## Why

A review whose target is a workspace folder records the workspace name and a path through `repos/` in `cited_code` for a finding in a clone under `repos/`, instead of the clone name and the path in the clone. `ReviewPipelineOrchestrator.generate_consolidated_report` gives `record_cited_code` one root for every finding (`src/devops_cli/ai/review/pipeline.py:3280-3284`), and `cited_code` uses that one root for both the project name and the relative file path (`src/devops_cli/ai/review/cited_code.py:33,47-48`). Issue #11854 reports this defect and asks that each cited file name the clone that holds it.

## What Changes

- Resolve the repository checkout root for each cited file in `src/devops_cli/ai/review/cited_code.py` instead of using the reviewed checkout root for every finding. The reviewed checkout root stays the boundary: a file outside it still records no cited code.
- For a workspace target, a finding in a clone under `repos/` now records the clone name in `CitedCode.project` and the path relative to the clone in `CitedCode.file`. Findings in two clones record their own clone. A review of one repository keeps the repository name and relative path.
- These are observable review session outputs in `findings.json` and `candidates.json`, so the change carries a spec delta for `review-workspace`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `review-workspace`: `CitedCode.project` and `CitedCode.file` come from the repository root of each cited file, so a workspace review names the clone of each finding and a single-repository review keeps its root.

## Impact

- Source: `src/devops_cli/ai/review/cited_code.py`.
- Tests: `tests/ai/review/test_cited_code.py`.
- No change to the cited-code record format, finding locations, report rendering, settings, dependencies or network egress. `ReviewPipelineOrchestrator.generate_consolidated_report` keeps passing the reviewed checkout root as the boundary.

## Feasibility

**Premise verdict:** holds

- The checkout is version 0.439.7 (`pyproject.toml:7`).
- A probe with a temporary workspace holding `.git`, `AGENTS.md` and a clone at `repos/owner/name` with `.git`, `pyproject.toml` and six lines of `runner.py` ran `uv run --no-sync python` against `record_cited_code([finding at repos/owner/name/runner.py:6], lambda p: workspace / p, workspace)`. The current call printed `project='workspace' file='repos/owner/name/runner.py' line=6`. `find_repo_root` on the cited file gave the clone root, `main_checkout_of(root).name` printed `name` and the relative path printed `runner.py`.
- The source confirms the single root: `generate_consolidated_report` passes `find_repo_root(self.target_dir)` to `record_cited_code` (`src/devops_cli/ai/review/pipeline.py:3280-3284`), and `cited_code` sets `project=main_checkout_of(root).name` and `file=resolved.relative_to(root).as_posix()` from that one `root` (`src/devops_cli/ai/review/cited_code.py:33,47-48`). `find_repo_root(workspace)` returns the workspace because it holds `.git` (`src/devops_cli/core/repo.py:43-59`).
- `nearest_checkout` returns the nearest directory holding `.git`, or None outside a checkout (`src/devops_cli/core/repo.py:444-446`), and the review checkout code already uses it to find the checkout of a target (`src/devops_cli/review/checkout.py:54`).

## Existing Tool Considered

The alternatives check recorded in #11854 on 2026-12-27 found no open, maintained tool: searches for a tool that maps each finding in a multi-clone workspace to its clone and builds the report returned no tool. This is a fix inside the project's own review code, which an external tool does not replace. The change builds instead: one small root-resolution change in `cited_code` over existing `nearest_checkout` and `main_checkout_of` helpers (`src/devops_cli/core/repo.py:324-333,444-446`) and two tests. Cost: about 15,000 tokens to build, about 2,000 tokens to keep and fix, and about 1 hour elapsed. Internal code deleted: none; the single-root calculation in `cited_code` is replaced by the per-file root resolution, and no helper or caller is removed.
