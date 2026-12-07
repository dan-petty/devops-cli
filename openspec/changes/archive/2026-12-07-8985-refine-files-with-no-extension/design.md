# Design

## Decisions

- Use `_WHOLE_PATH_RE` for whole-string fields (`_checkout_path`, `_is_valid_source`) and `_CITED_PATH_RE` (code-spanned path or unbackticked path with extension or `/`) for free text (`text_paths`, `_cited_matches`).
- Replace `git cat-file -e` with `git cat-file -t` inside `_read_git_file` and require `"blob"` so `_is_valid_source` and `_collect_cited_files` never read a git `tree` object as file content, while `_checkout_path` and `_tree_holds` preserve directory watching (`#6444`).
- Leave extension filters `_is_probed_path` in `stage_probe.py` and `_is_file` in `consolidate_shortlist.py` unchanged.

## Rejected alternatives

- Matching every bare single word as a free-text path candidate: rejected because each non-file candidate triggers full tracked-path scans or git lookups.
- Hardcoding well-known filenames (`Makefile`, `Dockerfile`, etc.): rejected because repositories hold arbitrary extensionless files (`CODEOWNERS`, `justfile`).
