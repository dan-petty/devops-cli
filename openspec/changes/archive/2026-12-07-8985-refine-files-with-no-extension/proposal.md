# Proposal: #8985

## Why

Refine previously required a dot and file extension on every repository path in `_CITED_PATH_RE`. As a result, refine could not watch, read, or cite files with no extension such as `Dockerfile`, `Makefile`, `LICENSE`, `.devcontainer/Dockerfile`, or `.github/CODEOWNERS`.

## What Changes

- Split whole-string path matching (`_WHOLE_PATH_RE` for `_checkout_path` and `_is_valid_source`) from free-text path matching (`_CITED_PATH_RE` for `text_paths` and `_cited_matches`).
- Accept free-text paths with no extension only inside code spans (backticks) or with a `/` directory segment so ordinary English words never become candidates.
- Check `git cat-file -t <sha>:<path>` in `_read_git_file` and accept only `blob` objects so directories are rejected as answer sources and cited context files, while wait paths preserve `#6444` directory semantics.
- Document the rule in `docs/roadmap/refine.md`.

## Capabilities

### Modified Capabilities

- `roadmap-refine/waits`: support citing and watching repository files with no extension.

## Impact

- `src/devops_cli/roadmap/refine/refine.py`
- `docs/roadmap/refine.md`
- `tests/support/roadmap_refine.py`
- `tests/roadmap/refine/test_roadmap_refine_person_wait.py`
- `tests/roadmap/refine/test_roadmap_refine_cited_paths.py`

## Feasibility

Verified against `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stage/stage_probe.py`, and `src/devops_cli/roadmap/consolidate_shortlist.py`. Downstream callers in `stage_probe.py` and `consolidate_shortlist.py` keep their own extension filters unchanged.

## Existing Tool Considered

Reused Git (`git ls-tree -r` and `git cat-file -t`) already in use in `refine.py` rather than adding a static filename table such as `identify`, which misses repository-specific files and is a dev-only dependency.
