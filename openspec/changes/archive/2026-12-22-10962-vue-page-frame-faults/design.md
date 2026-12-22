# Design

## Decisions
- Use existing design breakpoint token `breakpoint.lg` (`75rem`) for `.docs-site__grid` sidebar layout so no new breakpoint is introduced.
- Keep `FONTS_HREF` in `src/devops_cli/docs/vue_pages.py` as the single constant imported by `tests/docs/test_vue_pages.py`.
- Use a lookahead regex for `<link>` external stylesheet detection so `href` before `rel` is matched equally.
- Replace space-dot footer separators with `&nbsp;·` so wrapped lines never begin with `·`.

## Rejected alternatives
- Introducing a custom non-token breakpoint width (violates design token rules).
- Hardcoding a duplicate font URL literal in tests.
