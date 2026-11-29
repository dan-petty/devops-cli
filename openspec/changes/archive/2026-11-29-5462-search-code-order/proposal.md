# Proposal: #5462

## Why
`search_code` runs `git grep` over the whole commit in path order and keeps at most 240 lines or 8,000 characters. Matches in `CHANGELOG.md`, `docs`, and `openspec/changes/archive` fill the answer before code lines in `src/` or `tests/`, long lines spend the character budget, and the cut notice does not tell the model where left-out matches live.

## What Changes
- Exclude `openspec/changes/archive` by default with a `:(exclude)openspec/changes/archive` pathspec when `path` is empty.
- Add an optional `path` argument to `InvestigationTools.search_code` (shared by `StageTools`) to search a repository directory or git pathspec, including the archive.
- Order matches so code files appear before `.md`, `.rst`, and `.txt` documents while preserving path order within each class.
- Cut each formatted match line to at most 200 characters.
- When the answer is cut, run `git grep --count` and append `left out: <dir> <count>, ...` for top directories with left-out matches.
- Update the `search_code` docstring and `src/devops_cli/ai/tasks/roadmap_stage_tools.md` so the model knows the rules.

## Capabilities
- `roadmap-stage/toolbox` (modified)

## Impact
- `src/devops_cli/roadmap/refine/refine_investigation.py`: shared `InvestigationTools.search_code` implementation.
- `src/devops_cli/ai/tasks/roadmap_stage_tools.md`: planner tool guidance for `search_code`.
- `tests/roadmap/refine/test_roadmap_refine_investigation.py` and `tests/roadmap/stage/test_roadmap_stage_tools.py`: unit and toolbox behavior coverage.

## Feasibility
Confirmed against `src/devops_cli/roadmap/refine/refine_investigation.py` (`InvestigationTools.search_code`, lines 289-314), `src/devops_cli/roadmap/stage/stage_tools.py` (`StageTools` inheriting `InvestigationTools`), and `src/devops_cli/ai/tasks/roadmap_stage_tools.md` (line 7). `git grep` pathspec magic and `--count` work directly against pinned commits with no checkout side effects.

## Existing Tool Considered
`git/git` (`https://github.com/git/git`) is already in use via `self._git("grep", ...)`. Its pathspec magic covers `:(exclude)openspec/changes/archive` and `:(glob)` path filters, and `--count` computes exact per-file totals without reading full lines into memory. Code-first ordering, the 200-character per-line cut, top-directory left-out counts, and model documentation are thin custom formatting in `InvestigationTools.search_code`.
