# Remove the wording of the deleted Jev completeness check

## Why

Closes #8832. #8795 deleted the Jev completeness check (#8474). Two lines on `main` still name its diff cap: the docstring of `context_window` in `src/devops_cli/ai/jev.py` and the Purpose of the living spec `jev-limits`. A reader looks for a diff cap that no code holds. `openspec archive` keeps the Purpose of a spec that exists, so the Purpose is edited by hand in the pull request that archives this change.

## What Changes

- The docstring of `context_window` says that a change of the model data changes the window.
- The Purpose of `openspec/specs/jev-limits/spec.md` names the context window of the Jev decision model only.

## Capabilities

None. The change edits two lines of text, so it carries no spec delta (`skip_specs`).

## Impact

No behavior changes. `git grep -i completeness` on both files finds nothing.

## Feasibility

`git grep -n -i "diff.cap\|diff_cap" -- openspec/specs/jev-limits src/devops_cli/ai/jev.py` finds no other use of the cap, and the requirements of `jev-limits` name the window only.

## Existing Tool Considered

None is necessary: the change edits text. `git grep` finds the wording.
