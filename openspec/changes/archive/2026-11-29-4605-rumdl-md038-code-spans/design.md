# Design

## Decisions
- Add `"MD038"` to `enable` in `.rumdl.toml` alongside `"MD051"` and `"MD057"`, add `"MD038"` and a planted trailing-space code span (`\`x \``) to `check_rumdl_reports_each_defect` in `tests/gate/rumdl_links.py`, and include tracked Markdown paths under `openspec/specs/` in `in_scope_documents`.
- Rewrite split nested-backtick spans using longer delimiter runs (`\`\`...\``\``) with single space padding when the content starts or ends with a backtick, and rewrite deliberate trailing-space prose prefixes so the code span holds the trimmed prefix and surrounding text states `ends with a space`. Avoid `rumdl fmt`, which blindly trims spaces and breaks literal prefix descriptions or split spans.
- Update `CONTRIBUTING.md`, `docs/SDLC.md`, and `docs/TESTING.md` to document `MD038` and the `openspec/specs` scope, and verify scope, document mentions, and `docs/roadmap/stage.md` prefix tokens offline in `tests/invariants/test_rumdl_links.py`.

## Rejected alternatives
- Running `rumdl fmt` discards semantic trailing spaces and leaves split nested-backtick spans broken.
- Adding a separate pytest process invocation of `rumdl` violates the CI gate separation rule (`tests/gate/rumdl_links.py` owns `rumdl` runs).
