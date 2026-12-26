# Proposal: #11763

## Why

The job Docs Site Build opens each page with a diagram in a browser. The theme gets Mermaid at run time from `https://unpkg.com/mermaid@12/dist/mermaid.min.js`, so a fault of that CDN fails a pull request that changed no diagram. It did so on 2026-12-26 in #11761. The address names a major version only, so the library can also change with no commit.

## What Changes

- `web/docs-site/package.json` and `package-lock.json` pin one version of Mermaid with its sha512. Renovate updates the two files and stays below version 13: with 13.0.0, each diagram of the site fails the color check, and Docs Site Build is no required check.
- The stage of `devops docs site build` runs `npm ci --ignore-scripts` on these pins and copies `mermaid.min.js` into the pages.
- `overrides/main.html` loads that file on each page with a diagram, before the script of the theme.
- `.github/scripts/docs_theme_check.py` refuses each request of a diagram page to another host. It fails when a page that it opens requests a script from another host, or when the HTML of any page holds a script element with such an address.
- `devops docs site build` gets `--dry-run`. The build now sends requests to the npm registry, and its dry run stopped with an unexpected error before.
- The hook `osv-scanner` also reads the new lockfile.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: the site holds its own copy of Mermaid at a pinned version, the site check refuses other hosts, and the build has a dry run.

## Impact

- Code: `src/devops_cli/docs/site.py`, `src/devops_cli/commands/docs.py`, `overrides/main.html`, `.github/scripts/docs_theme_check.py`.
- The build of the Zensical site needs `npm` on `PATH`. The runner image of GitHub and the devtools image hold it. The Vue renderer does not change, and it builds the published site.
- A build downloads 116 packages, or takes them from the cache of npm. It takes about 8 seconds longer without a cache.

## Feasibility

**Premise verdict:** holds, with one correction

- The refine step of the item says that Zensical has no setting for a local file. The theme needs none. The script of Zensical 0.1.8 loads the CDN file only when no global `mermaid` exists: `typeof mermaid=="undefined"||mermaid instanceof Element?pt("https://unpkg.com/mermaid@12/dist/mermaid.min.js"):U(void 0)`. This is the behavior that the documents of Material for MkDocs, the origin of the theme, describe for `extra_javascript`.
- `extra_javascript` loads a file on each page. Mermaid has 5.8 MB and 7 of 181 pages hold a diagram, so the block `scripts` of the template override loads it on these pages only.
- The root `package.json` is the wrong place for the pin. Mermaid installs 208 MB, and `npm ci` of the root runs in each checkout and in a job of each pull request.
- Proof with a real browser: the new check exits 0 on the built site with each request to another host refused. On the same site without the local file it exits 1 and names the unpkg address.

## Existing Tool Considered

Mermaid stays the library. `npm ci` (npm, in use) downloads it, checks the sha512, and keeps a cache, so the project writes no download code. Cost of the internal part: about 60,000 tokens to build and 5,000 tokens to keep, and 1 hour elapsed.
