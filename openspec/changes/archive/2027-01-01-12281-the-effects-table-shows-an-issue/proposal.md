# Proposal: #12281

## Why

The weekly project review table "Improvements and their effect" shows an effect row's issue number as `7,001` in place of `#7001` and its flags as Python list text `['spike', 'release']` in place of `spike, release` (#12281). The effects chart is deleted, so this table is now the only place that shows each effect, and a reader cannot copy the issue reference or read the flags as text. This change gives the shared table cell formatter of the review page a rule for an issue number and a rule for a list, so every table renders both cases the same way.

## What Changes

- In `src/devops_cli/roadmap/project_review/page.py`, format a numeric cell of an `item` or `issue` column as `#<number>` with no thousands separator, and a list or tuple cell as its items joined with `, `, with an empty list shown as `-`. The rule lives in the shared formatter `_clean_table_columns_and_rows` and `_format_cell_number`, so the "Improvements and their effect" table and the other review page tables use it.
- Add offline tests in `tests/roadmap/project_review/test_review_page.py` that render a review page through `render_review_page` with an effect row that has item `7001` and two flags, an invalid signal line row with issue `7001`, and an effect row with no flags.
- No document change: no document describes the cell format of this table.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-page`: a review page table renders a numeric `item` or `issue` cell as `#<number>` with no thousands separator, and a list cell as its items separated by `, `.

## Impact

- Changed source: `src/devops_cli/roadmap/project_review/page.py`.
- Tests: `tests/roadmap/project_review/test_review_page.py`.
- No change to stored review data, `EffectRow`, `InvalidSignalRow`, the page template, any command, setting, dependency or document.

## Feasibility

**Premise verdict:** holds

- The formatting is at `src/devops_cli/roadmap/project_review/page.py:311-360`. `_clean_table_columns_and_rows` formats a number with `_format_cell_number` (`page.py:355`), which returns `format_number(raw)` (`page.py:321`), and `format_number` gives `7,001` for 7001 (`presentation.py:130-140`). It formats every other value with `str(raw)` (`page.py:357`), which gives Python list text for a list.
- A render of a review page with `uv run python` on commit `219cfdb22` gave `7,001` in the Item cell and `[&#39;spike&#39;, &#39;release&#39;]` in the Flags cell for an effect row with `item: 7001` and `flags: ["spike", "release"]`. The same render gave `7,001` for an invalid signal line row with `issue: 7001`.
- The table takes both row types at `page.py:854` (`effect_display = [*si.effects, *si.invalid_signal_lines]`) and gives them to `_rows_table` (`page.py:918`), which calls the shared formatter (`page.py:819`). `EffectRow` declares `item: int` and `flags: tuple[str, ...]` (`effect_rows.py:63,79`), and `InvalidSignalRow` declares `issue: int` (`signal_links.py:39`).
- Other tables of the self-improvement section already carry an issue number as a string with `#` (`self_improvement.py:335`, `"ref": f"#{row.item}"`), so the numeric `item` and `issue` cells are the cells without the rule.
- No live read of the cluster, a metric store or a provider account is necessary: the page renders offline from `ReviewData`.

## Existing Tool Considered

The alternatives check in #12281 records verdict `none`: the searches found general Python list and number formatting helpers and pandas styles, but no open, maintained tool covers the in-project rule that a review table renders `#` issue numbers and comma-separated lists. This change edits the existing formatter in `src/devops_cli/roadmap/project_review/page.py:311-360`; it builds no new tool. Written cost: about 3,000 tokens to build, 1,000 tokens to keep and fix, and 15 minutes elapsed. Internal code deleted: none; the change adds the two rules to the existing formatter.
