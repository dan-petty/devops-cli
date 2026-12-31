# Proposal: #12139

## Why

A picture of the parts of a project tells a reader in seconds what the project does. GitHub shows such a picture in the theme of the reader with a `<picture>` block, but the docs sites refuse the block as raw HTML, and README.md is the home page of each site. So no published README can have a picture (#12139).

## What Changes

- The Vue renderer reads the picture pair of rule D3 of `docs/DESIGN.md`. It writes two images of its own, and the stylesheet shows the one of the theme.
- The light picture of the home page is the image of a link preview when the settings name no image.
- README.md and ARCHITECTURE.md of devops-cli get the first picture pair, `docs/assets/parts.mmd`.

The change fits one pull request, together with #12142, which changes the same renderer, stylesheet and site test.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the picture pair, and the image and the address of a link preview.

## Impact

- Changed: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/design/css/docs-site.css`, the help of `devops docs site build`, `docs/DESIGN.md`, `docs/SDLC.md`, `README.md` and `ARCHITECTURE.md`.
- Each repository that uses the shared Pages workflow gets the change with its next site build. A repository with no `site_url` gets `og:url` also.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- `build_vue_docs_site()` of e5cafd31b with `strict` stops at a `<picture>` block: `DocsSiteError` names `README.md:3`.

## Existing Tool Considered

`markdown-it-py` is the parser of the renderer, and its rule interface (`block.ruler.before`) reads the block, so the change adds no HTML sanitizer such as `nh3`. A sanitizer permits tags, and the rule needs one exact block. `tools/pair.sh` of dan-petty/technoscaper draws the pictures (ADR 0083).
