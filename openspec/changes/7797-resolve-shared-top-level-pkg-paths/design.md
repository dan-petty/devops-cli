# Design

## Decisions

- In `_missing_concrete_path`, when `seg0 in tree.top_entries` and `_path_matches(..., include_pkg=False)` is false, return `candidate` immediately only when `seg0 not in tree.package_suffixes`; otherwise fall through to check `src/devops_cli/<candidate>`, returning `candidate` if `ext` is absent from `tree.package_suffixes[seg0]` (since `seg0` is a tracked top-level directory such as `docs/` or `github/`) or if `_path_matches(..., include_pkg=True)` fails.
- Update `_missing_placeholder_path` to pass `include_pkg=seg0 in tree.package_suffixes` when `seg0 in tree.top_entries`.

## Rejected alternatives

- Returning `None` when `seg0 in tree.top_entries` and `ext not in tree.package_suffixes[seg0]` would hide real typos in tracked top-level directories that happen to share a package name (e.g. `docs/OLD_GUIDE.md` when `src/devops_cli/docs/*.py` exists).
- Rewriting `docs/SELF_IMPROVEMENT.md` only masks the resolver defect for future top-level/subpackage name collisions.
