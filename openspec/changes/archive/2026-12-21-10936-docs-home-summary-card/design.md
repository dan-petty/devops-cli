# Design: #10936

The card is a part of the page template in `_render_page_html`, so the change deletes it there. The page then holds no data for the script, and the script element `docs-page-data` goes away with it.

## Rejected alternatives

- **Hide the card with CSS.** Rejected: the page then still holds the element and the data, and each site downloads them.
- **Put a real summary into the card.** Rejected: the issue asks for a home page that starts with the text of `README.md`, and a summary needs a model call at build time.
- **Delete the code of the card from `web/src/main.ts` and build the bundle again.** Rejected for this change: `make web-ui` from the unchanged source changes `devops-ui.iife.js` (Vue 3.5.47 becomes 3.5.48), so the pull request would also hold a dependency update. The code does nothing without the element.
