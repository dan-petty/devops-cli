# Proposal: #12142

## Why

Five faults of the docs sites cost a reader time (#12142). A missing address gives the 404 page of GitHub, with no way back. A page has no link to report a mistake. Each diagram has a name that tells nothing. The bands of a code block cut its lines. The rules for agents are a page of each site.

## What Changes

- Each site gets `404.html` with links that start at the root of the site.
- The footer of each page gets the link `Report a mistake`.
- The name of a diagram holds the nearest heading before it.
- A green-bar band has the height of one line of the text.
- `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` are no pages of a site.

The change fits one pull request, together with #12139, which changes the same renderer, stylesheet and site test.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the 404 page, the link to report a mistake, the name of a diagram and the documents that are no pages.
- `design-tokens`: the height of a green-bar band.

## Impact

- Changed: `src/devops_cli/docs/site.py`, `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/design/css/docs-site.css`, `src/devops_cli/design/css/phosphor.css`, `web/src/diagrams.ts` with its built bundle, `docs/DESIGN.md`, `docs/SDLC.md`, `.nav.yml`, the path filters of `pages.yml` and `docs-site.yml`.
- Each repository that uses the shared Pages workflow gets the change with its next site build.
- `phosphor.css` changes, so each copy that `devops design export` wrote in another repository is one state older than the package until its next export.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- The published site at e5cafd31b holds no `404.html`, and its page `AGENTS/` is in the navigation.
- In Chromium 161, a code block has a line of 21 px and a band of 38.4 px.

## Existing Tool Considered

VitePress and Zensical have a 404 page and an edit link of their own. The Vue renderer replaced Zensical for the published sites, so the parts go into the renderer that is in use.
