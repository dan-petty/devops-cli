# Proposal: #12140

## Why

The published documents had 13 flowcharts, and each one had a box name of more than 28 characters (rule D4 of `docs/DESIGN.md`). The longest name had 82. One flowchart had 29 boxes and 2 lines, so it was a list. On the site of the Vue renderer, 9 of the 13 were wider than the text column of 848 px in a window of 1280 px, and 8 had a ratio outside the limits of D5. No check read the limit of D4, so a new flowchart could break it again.

## What Changes

- Five flowcharts stay, with short names: the overview of `ARCHITECTURE.md`, the review and the telemetry of `docs/SDLC.md`, the review loop of `docs/SELF_IMPROVEMENT.md` and the tuning loop of `docs/guidelines/agentic-jobs.md`. The text or the table beside each one holds the detail of the old names.
- The other eight become a table, a numbered list, or the list that was already below them.
- Three hooks of `pygrep` refuse a longer name of a box, a 16th box and a 7th group.
- The change deletes no code and adds no dependency. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: a commit refuses a published flowchart with a box name of more than 28 characters, more than 15 boxes or more than 6 groups.

## Impact

- Changed: `ARCHITECTURE.md`, `docs/`, `.pre-commit-config.yaml`.
- A person or an agent that writes a larger flowchart or a longer name gets the place at the commit and in `make lint`.

## Feasibility

**Premise verdict:** holds

- A count of the names in the old texts gives 30 to 82 characters for the longest name of each flowchart.
- A build of the site before the change and a measurement in Chromium at 1280 px gave the widths and the ratios of the section Why.

## Existing Tool Considered

`pygrep` of pre-commit runs the check, as the hook `pygrep-mermaid-graph` does, so the change builds no program. `mermaid-cli` tells if a text is valid and has no limit for a name.
