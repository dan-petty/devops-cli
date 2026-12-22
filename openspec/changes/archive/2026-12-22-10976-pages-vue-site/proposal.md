# Proposal: Document Vue GitHub Pages build in SDLC

## Problem

`docs/SDLC.md` states that `.github/workflows/pages.yml` runs `uv run devops docs site build --strict` and deploys `.data/site-src/site/` (the Zensical renderer). That is false. The workflow calls `dan-petty/github-workflows/.github/workflows/pages.yml`, which builds and deploys the Vue renderer.

## Change

- Update the `Pages` workflow paragraph in `docs/SDLC.md` to name the shared workflow and the Vue renderer, list the Vue renderer inputs, note that Zensical-only files do not change the published site, and clarify that `Docs Site Build` (Zensical) is a pull request check only.
- Add `tests/docs/test_sdlc_pages.py` to keep the paragraph accurate.
