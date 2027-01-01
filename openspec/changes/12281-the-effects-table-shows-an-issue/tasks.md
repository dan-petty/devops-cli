# Tasks

## 1. Format issue-number and list cells in the review page tables

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/page.py`, `src/devops_cli/roadmap/project_review/presentation.py`, `src/devops_cli/roadmap/project_review/effect_rows.py`, `src/devops_cli/roadmap/project_review/signal_links.py`, `tests/roadmap/project_review/test_review_page.py`. Changes: `tests/roadmap/project_review/test_review_page.py`, `src/devops_cli/roadmap/project_review/page.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/project_review/test_review_page.py`. Use the existing `_review_data()` builder and `SelfImprovementReview`, and call `render_review_page`; do not import the private `_clean_table_columns_and_rows` (`docs/TESTING.md`). Add an effect row with `item: 7001` and `flags: ["spike", "release"]` and assert the HTML holds `#7001` and `spike, release`, and holds no `7,001` and no Python list text. Add an invalid signal line row with `issue: 7001` and assert `#7001` and no `7,001`. Add an effect row with an empty flags list and assert the Flags cell is `-`. On the base these fail: the page renders `7,001`, `[&#39;spike&#39;, &#39;release&#39;]` and `[]`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_page.py` (fails before 1.2, passes after)
- [ ] 1.2 Change `src/devops_cli/roadmap/project_review/page.py`. In `_format_cell_number`, return `f"#{int(raw)}"` for a numeric value in an `item` or `issue` column, before the existing `value` unit rules. In `_clean_table_columns_and_rows`, render a list or tuple as `", ".join(str(item) for item in raw)` and an empty list or tuple as `-`, before the numeric and `str(raw)` branches. Extract a helper if the function exceeds the Ruff complexity or nesting caps in `CONTRIBUTING.md` Quality limits. Leave `is_num`, the template and stored data unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_page.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/project_review/page.py tests/roadmap/project_review/test_review_page.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/project_review/page.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/12281-the-effects-table-shows-an-issue/.openspec.yaml`. Changes: none.

- [ ] 2.1 Run the targeted review and self-improvement tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_page.py tests/roadmap/project_review/test_self_improvement_probe_errors.py tests/roadmap/project_review/test_effect_rows.py`
- [ ] 2.2 Validate the change folder.
  - Verification: `$ uv run devops openspec validate 12281-the-effects-table-shows-an-issue --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12281-the-effects-table-shows-an-issue` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/project_review/test_review_page.py` and post the pass line and the rendered Item and Flags cell texts (`#7001`, `spike, release`, and `-` for an empty list) in one comment on #12281.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
