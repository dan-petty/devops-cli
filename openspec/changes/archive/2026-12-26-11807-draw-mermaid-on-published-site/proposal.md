# Proposal: #11807

## Why

The published docs site shows the source text of each Mermaid diagram. The workflow `Pages` builds the site with `devops docs site build --renderer vue`, and that renderer writes a Mermaid fence as a normal code block and loads no library that draws it. 19 diagrams on 7 pages are affected. #11763 gave the pinned library to the Zensical site only, which no workflow publishes.

## What Changes

- The build of the Vue renderer uses the install step of the Zensical stage, `_write_mermaid`: `npm ci` with the pins of `web/docs-site/`, which checks the sha512 of each package. The site then holds `docs/assets/js/mermaid.min.js`.
- Only a page with a Mermaid fence loads the file, after the UI bundle, so the theme and the search field do not wait for it.
- The UI bundle draws each fence with the Mermaid theme `base` and the token colors, and draws it again when the theme changes. `securityLevel` is `strict`.
- A diagram keeps its size and scrolls in its own box with a name. Its source is in a closed box after it. With no script, and for a diagram that Mermaid cannot read, the code block stays.
- `docs_theme_check.py --vue` opens each page with a diagram in Google Chrome. The job Docs Site Build builds the Vue site and runs it.
- `devops docs site build --renderer vue --dry-run` names the npm command too.
- The first commit of the git graph in `docs/SDLC.md` gets a shorter label, because the label covered the name of a branch.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the Vue site draws the Mermaid diagrams, and a check fails for a diagram that is not drawn.

## Impact

- Code: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/commands/docs.py`, `src/devops_cli/design/css/docs-site.css`, `web/src/diagrams.ts` with the built bundle, `.github/scripts/docs_theme_check.py`, `docs-site.yml` and `pages.yml`.
- The workflow `Pages` now runs `npm ci`. When the npm registry does not answer, the build stops and the site of the last build stays online.
- The site grows by 5.8 MB, one file. Another repository that uses the shared workflow and has no `web/docs-site/package-lock.json` gets the same site as before.

## Feasibility

**Premise verdict:** holds

- `grep -c 'class="language-mermaid"'` on the site that the main branch builds gives 19 fences on 7 pages, and no page loads a library.
- The called workflow at its pinned commit runs the build in the image `ghcr.io/dan-petty/devtools:1.17.1`. The Dockerfile of that tag installs `npm` and runs the same `npm ci` command for its own tools. The job has no egress rule, and it already loads packages from PyPI and the source from GitHub. `web/docs-site/package-lock.json` names one host, `registry.npmjs.org`.
- That job runs `uvx --from git+https://github.com/dan-petty/devops-cli.git@main`, so the merge publishes the change.
- Proof with a real browser: `docs_theme_check.py --vue` exits 0 on the site of this change in 11 seconds and exits 1 on the site of the main branch.

## Existing Tool Considered

Mermaid stays the library, and its functions `initialize` and `render` do the work. A render to SVG at build time with `@mermaid-js/mermaid-cli` needs a browser in each build and gives one theme only. The change deletes no internal code. Cost of the internal part, `web/src/diagrams.ts` with 128 lines: about 80,000 tokens to build and 5,000 tokens to keep, and 2 hours elapsed.
