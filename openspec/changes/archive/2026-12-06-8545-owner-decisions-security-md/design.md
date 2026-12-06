# Design

## Decisions
- Extract sections by level-2 Markdown heading via `_markdown_section` and unwrap `**bold**` markers via `_strip_bold` so `Only a person` matches literally at the start of the indexed quote.
- Read `SECURITY.md#agent-steps` (carrying the section's `2026-12-03` date) then `AGENTS.md#rules-for-every-task` (`date=""`, because `AGENTS.md` states no date), followed by dated `OWNER` issue comments.
- Resolve both files from `find_repo_root()` first, falling back to `_PACKAGE_ROOT` when the installed package runs outside a checkout.

## Rejected alternatives
- Retain ADR 0038 as a fallback source: rejected because it leaves stale duplicate decisions and violates the acceptance check prohibiting `0038` in `resolve.py`.
- Adopt `markdown-it-py`: rejected because tokenization alone still requires the same section/bullet/anchor extraction rules.
