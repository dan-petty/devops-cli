# Tasks

## 1. The home page without the card (behavior)

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py` (`_render_page_html`), `web/src/main.ts` (`hydrateDocsPage`).
Changes: `src/devops_cli/docs/vue_pages.py`, `tests/docs/test_vue_pages.py`.

- [x] 1.1 Add the failing test: the main part of the home page starts with the first heading, the page holds no mark of the card, and the footer holds the version and the commit.
  - Verification: `$ uv run pytest tests/docs/test_vue_pages.py -k home_page_starts`
- [x] 1.2 Delete the card, its data and the parameter `total_pages` from `_render_page_html`.
  - Verification: `$ uv run pytest tests/docs/test_vue_pages.py`

## Workflow follow-up

- The code of the card in `web/src/main.ts` and the build of the bundle: #10937, which writes the page frame of the Vue site again.
- A second agent in a separate session compares the home page of `https://dan-petty.github.io/resume/` with the acceptance criteria of #10936 in one comment, after the next Pages run of dan-petty/resume.
- Pending a person: the merge of the pull request, because only a person merges a pull request outside homelab.
