# Proposal: #12139

## Why

A picture of the parts of a project tells a reader in seconds what the project does. GitHub shows such a picture in the theme of the reader with a `<picture>` block, but the docs sites refuse the block as raw HTML, and README.md is the home page of each site. So no published README can have a picture (#12139). Four other faults of the same sites cost a reader time: a missing address gives the 404 page of GitHub, a page has no link to report a mistake, each diagram has a name that tells nothing, and the bands of a code block cut its lines. Also, the rules for agents are a page of each site (#12142).

## What Changes

- The Vue renderer reads the picture pair of rule D3 of `docs/DESIGN.md`. It writes two images of its own, and the stylesheet shows the one of the theme.
- The light picture of the home page is the image of a link preview when the settings name no image.
- Each site gets `404.html` with links that start at the root of the site.
- The footer of each page gets the link `Report a mistake`.
- The name of a diagram holds the nearest heading before it.
- A green-bar band has the height of one line of the text.
- `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` are no pages of a site.
- README.md and ARCHITECTURE.md of devops-cli get the first picture pair, `docs/assets/parts.mmd`.

The change fits one pull request, because each part changes the same renderer, stylesheet and site test.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the picture pair, the 404 page, the link to report a mistake, the name of a diagram, the image of a link preview and the documents that are no pages.
- `design-tokens`: the height of a green-bar band.

## Impact

- Changed: `src/devops_cli/docs/site.py`, `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/design/css/docs-site.css`, `src/devops_cli/design/css/phosphor.css`, `web/src/diagrams.ts` with its built bundle, the help of `devops docs site build`, `docs/DESIGN.md`, `docs/SDLC.md`, `README.md`, `ARCHITECTURE.md`, `.nav.yml`, the path filters of `pages.yml` and `docs-site.yml`.
- Each repository that uses the shared Pages workflow gets the change with its next site build. A repository with no `site_url` gets `og:url` also.
- `phosphor.css` changes, so each copy that `devops design export` wrote in another repository is one state older than the package until its next export.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- `build_vue_docs_site()` of e5cafd31b with `strict` stops at a `<picture>` block: `DocsSiteError` names `README.md:3`.
- The published site at e5cafd31b holds no `404.html`, and its page `AGENTS/` is in the navigation.
- In Chromium 161, a code block has a line of 21 px and a band of 38.4 px.

## Existing Tool Considered

`markdown-it-py` is the parser of the renderer, and its rule interface (`block.ruler.before`) reads the block, so the change adds no HTML sanitizer such as `nh3`. A sanitizer permits tags, and the rule needs one exact block. `tools/pair.sh` of dan-petty/technoscaper draws the pictures (ADR 0083).
