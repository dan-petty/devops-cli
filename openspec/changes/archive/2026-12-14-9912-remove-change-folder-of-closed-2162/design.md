# Design

## Decisions

- **Delete the unbuilt change folder instead of archiving it.** An archive records delivered work (`docs/ROADMAP_WORKFLOW.md`). Issue #2162 closed as not planned and folded its 17 test files into #6420, so its active change folder must be deleted with `git rm -r`.
- **Keep unrelated files and tests unchanged.** References to `2162-mutation-runs-decide-which-of-the` in `tests/docs/test_docs_stale_issue.py` and `openspec/specs/docs-reference-checks/spec.md` are synthetic string examples in unit tests and living specs, not reads of the real folder on disk.

## Rejected alternatives

- **Archive `2162-mutation-runs-decide-which-of-the`.** Archiving records #2162 as delivered work, which is false because #2162 closed as not planned.
- **Leave the active change folder on `main`.** Leaving it causes `devops roadmap inbox` to flag a `stale_change` item and misleads agents into treating #2162 as active planned work.
