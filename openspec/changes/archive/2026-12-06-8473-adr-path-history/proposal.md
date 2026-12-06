# 8473: Guard accepted ADR code-span paths with Status History lines

## Why

Accepted ADRs stay frozen after approval, so renames or deletions of files named in an ADR body break those records when the change adds no dated `Status History` line. Adding the `adr-path-history` check prevents silent path drift while ignoring paths that were already missing before the change.

## What Changes

- Add `src/devops_cli/docs/adr_path_history.py` (`adr_path_history_problems`, `main`) and export `TrackedTree`, `tracked_tree_from_files`, and `missing_path_for_span` from `src/devops_cli/docs/path_collector.py` to detect renames or deletions of code-span paths named in accepted ADR bodies without an added line under `## Status History`.
- Register `adr-path-history` in `.pre-commit-config.yaml` on `pre-commit` and `manual` stages.
- Update `docs/adr/README.md` (`## Status History`) to name `adr-path-history` next to the rule and record tests in `tests/invariants/test_adr_records.py` and `tests/docs/test_docs_adr_path_history.py`.
- Confirm all five census records (`0007`, `0009`, `0023`, `0028`, `0042`) already hold dated `Status History` lines on `main` (zero body edits needed).
