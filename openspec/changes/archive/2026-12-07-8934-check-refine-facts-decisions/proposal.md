# Proposal: #8934

## Why
`devops roadmap refine` currently checks `refine_judge` only on Ready bot items, runs the judge with no repository tools and no ADR index, and lets proposals cite missing file paths, contradict owner decisions or ADRs, or emit an unchecked `cannot_build` verdict.

## What Changes
- Verify referenced repository file paths in proposal fields and `cannot_build` replies against the commit's tracked tree before calling `refine_judge`, recording form-check failure `unknown_path` when any non-target path is missing.
- Collect accepted ADRs (`docs/adr/`) and run `refine_judge` with read-only repository tools (`search_code`, `read_file`) when using a `Model` client, keeping plain `.chat_structured` stubs working.
- Run `refine_judge` on both bot and human-authored Ready items, and review `cannot_build` replies before accepting `CANNOT_BUILD`.
- Instruct `roadmap_refine_proposal.md` to mark planned new files as `*(target)*` and cite owner decisions in the issue body as well as ADRs.
- Bump `CONST_ROADMAP_REFINE_RULES_SINCE` so items previously marked `failed` are re-evaluated under the new rules.

## Capabilities
- `roadmap-refine/proposal`: Add `unknown_path` form check and advance `CONST_ROADMAP_REFINE_RULES_SINCE`.
- `roadmap-refine/review`: Extend `refine_judge` to all Ready items and `cannot_build` verdicts, with read-only code-search/read tools and the ADR index.
- `roadmap-refine/waits`: Fail `unknown_path` when `block_paths` cites a missing repository path.

## Impact
- `src/devops_cli/docs/path_collector.py`
- `src/devops_cli/roadmap/refine/refine.py`
- `src/devops_cli/roadmap/refine/refine_judge.py`
- `src/devops_cli/config/constants.py`
- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`
- `docs/roadmap/refine.md`

## Feasibility
Confirmed against `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/docs/path_collector.py`, and `tests/roadmap/refine/`.

## Existing Tool Considered
Reused `tracked_tree_from_files` and `_missing_path_for_span` in `src/devops_cli/docs/path_collector.py`, `InvestigationTools` (`search_code`, `read_file`) and `build_agent` for tool-enabled review, and `verify()` in `stage_verify.py`.
