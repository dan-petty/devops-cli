# Proposal: #10952

## Why
Three spacings of the phosphor layer differ from the concept that the layer follows (#10952). The gap after the mode of a link-card path is 8 px (4.2 px in the concept), so the path `drwxr-xr-x retric-ai/github-actions/` goes onto two lines in a grid of three cards at 1200, 1280 and 1440 px. The title of a link card and the title of a step have 12 px below them (16 px in the concept). A review of the first site that uses the layer (retric-ai/retric.ai) measured the three values.

## What Changes
- `src/devops_cli/design/css/phosphor.css`: `.phosphor-link-card__mode` has a right margin of `space.1`. `.phosphor-link-card h3` and `.phosphor-steps h3` have a bottom margin of `space.4`.
- `tests/design/test_phosphor.py`: one test of the four declarations and one browser test of the path.

## Capabilities
- Modified: `design-tokens`.

## Impact
A link card and a step panel have the heights of the concept. The title of a card that is not a link card keeps `space.3`: the concept has that gap below the head of such a card. A site that holds a copy of the layer gets the values when it runs `devops design export` again. The change is in the pull request of #10949, because the two items change the same files.

## Feasibility
- The concept CSS has `.ls .perm { margin-right: 0.5ch }`, `h1, h2, h3 { margin: 0 0 var(--space-4) }` and `.card-head { margin-bottom: var(--space-3) }`.
- The path is 36 characters. At 1280 px the path box of the concept is 307.3 px, which is 36.58 characters of Source Code Pro at 14 px (8.4 px each). With a gap of 8 px the line needs 310.4 px; with 4 px it needs 306.4 px.
- The two new tests, with the fixture `chrome_page` connected to Chromium 159: `2 failed` before the change (`lines: 2`, `gap: 8px`, `title: 12px`), `17 passed` after it.

## Existing Tool Considered
No tool is necessary: the change is three CSS declarations.
