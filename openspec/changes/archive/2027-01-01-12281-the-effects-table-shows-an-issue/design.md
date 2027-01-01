# Design

## Context

`_clean_table_columns_and_rows` in `src/devops_cli/roadmap/project_review/page.py:324-360` decides the text of each review page table cell. A value that is `None` or empty gives `-` (`page.py:352-353`), a number goes to `_format_cell_number` (`page.py:354-355`), and every other value goes to `str(raw)` (`page.py:356-357`). `_format_cell_number` formats only the `value` column by unit and calls `format_number` for every other column (`page.py:311-321`); `format_number` writes thousands separators (`presentation.py:130-140`).

The table "Improvements and their effect" takes both effect rows and invalid signal line rows (`page.py:854`: `effect_display = [*si.effects, *si.invalid_signal_lines]`) and builds them with `_rows_table` (`page.py:871,918`), which calls the shared formatter (`page.py:819`). `EffectRow` declares `item: int` and the list-valued fields `flags`, `displaced_keys` and `versions_seen` (`effect_rows.py:63,79-81`); `InvalidSignalRow` declares `issue: int` (`signal_links.py:39`). A render on commit `219cfdb22` gave `7,001` and `[&#39;spike&#39;, &#39;release&#39;]` for an effect row with `item: 7001` and `flags: ["spike", "release"]`, and `7,001` for an invalid signal line row with `issue: 7001`. Other tables of the self-improvement section already carry an issue reference as a string (`self_improvement.py:335`: `"ref": f"#{row.item}"`), so the numeric `item` and `issue` cells are the ones without the `#` rule.

The template renders each cell as `cell.text` with no column name (`review.html.j2:819,868,890`). The formatter has the column key and builds the text, so the rules belong there.

## Goals / Non-Goals

**Goals:**

- Render a numeric `item` or `issue` cell as `#<number>` with no thousands separator.
- Render a list or tuple cell as its items separated by `, `, and an empty list or tuple as `-`.
- Prove both through the public `render_review_page` interface with offline tests.

**Non-Goals:**

- Make an issue number a link.
- Change stored review data, effect evaluation, the page template or the other number formats.
- Add a library or a setting.

## Decisions

### D1: Add the rules to the shared table cell formatter

In `_format_cell_number` (`page.py:311-321`), return `f"#{int(raw)}"` when `col` is `item` or `issue`, before the existing `value` unit rules. This gives `#7001` for 7001 and no separator. `int(raw)` also gives a bare issue number for an integer-valued float, and follows the integer type of both columns.

In `_clean_table_columns_and_rows` (`page.py:324-360`), before the numeric branch, render a `list` or `tuple` value as `", ".join(str(item) for item in raw)`. When the join is empty, use the same `-` that an empty cell gives. Keep the existing `None` and empty-string `-` branch and the `str(raw)` branch for every other value.

Extract the cell text decision into a small helper if the added branches take `_clean_table_columns_and_rows` over the Ruff lint caps (`C901` 10, `PLR1702` 4, `CONTRIBUTING.md` Quality limits). Keep the `is_num` column metadata as it is computed from the raw values (`page.py:336-346`); only the cell text changes.

### D2: Test through the public page renderer

`docs/TESTING.md` says no test imports a private name from `devops_cli`. The tests therefore call `render_review_page` on a `ReviewData` built from the existing `_review_data()` helper in `tests/roadmap/project_review/test_review_page.py:137` with `SelfImprovementReview(effects=...)` and `invalid_signal_lines=...`, as the tests at `test_review_page.py:1000-1035` do.

The first test puts `item: 7001` and `flags: ["spike", "release"]` in an effect row and asserts that the HTML holds `#7001` and `spike, release` and holds no `7,001` and no Python list text. The second test puts `issue: 7001` in an invalid signal line row and asserts `#7001` and no `7,001`. The third test gives an empty flags list and asserts the cell is `-`. Jinja autoescape writes an apostrophe as `&#39;`, so the list assertion compares unescaped HTML or asserts the decoded cell text. On the base, all three tests fail: the formatter writes `7,001`, `[&#39;spike&#39;, &#39;release&#39;]` and `[]`.

### D3: Leave the documents and stored data unchanged

No document names the cell format of the effects table, so no document changes. `ReviewData` already stores the list fields (`data.py:522-524`) and the int columns, so no stored format or migration changes.

## Rejected alternatives

- **Preformat the effect rows in `_self_improvement_subsections` before `_rows_table`.** The table also receives `si.invalid_signal_lines` (`page.py:854`), whose `issue` is an int (`signal_links.py:39`) and still renders `7,001`; an effect row also carries `flags`, `displaced_keys` and `versions_seen` (`effect_rows.py:79-81`), and any other table with a list cell still renders Python syntax. The shared formatter fixes all of them in one place. This is also why the other tables of the section already pass `#<number>` strings in `self_improvement.py:335`: the rule belongs at the formatter, not at one row builder.
- **Format in the Jinja template.** The template renders `cell.text` with no column key (`review.html.j2:819,868,890`), because the formatter reduces each row to `text` and `is_num` (`page.py:349-357`). A template filter would have to receive the column key again and repeat the rule at three table loops. The formatter owns cell text.
- **Use a third-party table formatter or pandas styles.** The alternatives check in #12281 records verdict `none`; the searches found no open tool for the in-project `#` issue-number and comma-list rule. A new dependency for two string rules costs more to add, keep and fix than editing the existing formatter.

## Risks / Trade-offs

- A numeric `value` column keeps its unit formatting because the `item` and `issue` check comes before the `value` branch and the two names do not overlap. No figure row has a numeric `item` or `issue` column: `_rows_for_fact` and `_row_from_mapping` build only `label`, `value`, `entity`, `time` and `detail` (`page.py:166-206`), so the change affects the self-improvement tables only.
- The `item` column keeps `is_num: true`, so its `#7001` cell stays right-aligned in a numeric column. The acceptance criterion is the cell text, so the column flag stays unchanged.

## Open Questions

None.
