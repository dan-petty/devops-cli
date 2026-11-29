# Proposal: #7797

## Why

Adding `github/repository.yaml` creates a top-level `github/` directory in git (`TrackedTree.top_entries`). When a hand-written document references a package path whose first segment shares that name (such as `` `github/merge_readiness.py` `` in `docs/SELF_IMPROVEMENT.md:100`), `_missing_concrete_path` in `src/devops_cli/docs/path_collector.py` stops after checking `top_entries` and rejects the path even though `src/devops_cli/github/merge_readiness.py` exists. That breaks `devops docs check`, `Static Analysis`, and `Tests & Coverage` on PR #7792. Closes #7797.

## What Changes

- Update `_missing_concrete_path` and `_missing_placeholder_path` in `src/devops_cli/docs/path_collector.py` so when `seg0` matches both `tree.top_entries` and `tree.package_suffixes` and the top-level path does not match, resolution falls through to check `src/devops_cli/<candidate>` before reporting `candidate` as missing.
- Add tests in `tests/docs/test_docs_path_collector.py` covering resolved package paths, resolved placeholders, missing package modules, missing top-level files, and `DocGenerator.check_docs` when top-level `github/repository.yaml` exists.
- Add a requirement to `openspec/specs/docs-code-span-paths/spec.md` for shared top-level and subpackage names.

## Capabilities

- `docs-code-span-paths` (modified): fallback from tracked top-level directories to matching `src/devops_cli/` subpackages when the top-level path does not exist.

## Impact

- `devops docs check` and `DocGenerator.check_docs` pass on trees that hold both `github/repository.yaml` and documented `github/*.py` paths while still flagging genuinely missing files.
- Rollback: `git revert`.

## Feasibility

- Verified in `src/devops_cli/docs/path_collector.py:193-228` and `docs/SELF_IMPROVEMENT.md:100` (`github/merge_readiness.py`).

## Existing Tool Considered

Uses the repository's existing `TrackedTree` and `_path_matches` resolver in `src/devops_cli/docs/path_collector.py`. No external tool applies to this internal `src/devops_cli/` shortcut convention. Estimated cost: ~2k tokens, ~15 minutes.
