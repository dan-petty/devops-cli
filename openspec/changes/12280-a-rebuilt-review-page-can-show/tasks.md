# Tasks

## 1. Order tied subsystems by name in chart-si-config-limits

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/page.py`, `tests/roadmap/project_review/test_review_page.py`. Changes: `tests/roadmap/project_review/test_review_page.py`, `src/devops_cli/roadmap/project_review/page.py`.

- [ ] 1.1 Write the failing tests first in `tests/roadmap/project_review/test_review_page.py`. Import `_si_config_limit_charts` from `devops_cli.roadmap.project_review.page`. Build `config_limits` rows in the form that `collect_config_limits` returns, with `setting`, `live`, `default` and `factor` keys, as the existing test of the chart does. First test: two subsystems of the same count, `roadmap.alpha.check` and `roadmap.zulu.check`, one row each, and assert that the `labels` of chart `chart-si-config-limits` are `["roadmap.alpha", "roadmap.zulu"]`. Second test: 14 subsystems that each hold one row, named so that the ascending order is known, and assert that `labels` holds 12 rows and equals the first 12 names in ascending order. Third test: one set of rows of 14 tied subsystems built twice in one helper that starts `sys.executable -c` with `PYTHONHASHSEED` set to `1` and to `2`, where the child prints the `labels` and the `datasets` of chart `chart-si-config-limits` as JSON, and assert that the two outputs are equal. On the base, the first and the second test fail because `page.py:757-760` keeps the set order, and the third fails for the seeds that order the set differently.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_page.py -k "config_limit"` (fails before 1.2, passes after)
- [ ] 1.2 Change the sort in `_si_config_limit_charts` in `src/devops_cli/roadmap/project_review/page.py:757-760` to use the name as the second key: `key=lambda p: (-(prefix_default[p] + prefix_overridden[p]), p)`. Change nothing else in the function: keep the 12-row cut, the note line, the datasets and their colors, and the drift chart.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_page.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/project_review/page.py tests/roadmap/project_review/test_review_page.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/project_review/page.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/12280-a-rebuilt-review-page-can-show/.openspec.yaml`. Changes: none.

- [ ] 2.1 Run the tests of the project review page and of the charts that read its data.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/`
- [ ] 2.2 Prove that the change folder and the documents are valid. Both commands pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && uv run devops openspec validate 12280-a-rebuilt-review-page-can-show --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12280-a-rebuilt-review-page-can-show` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/project_review/test_review_page.py` on `main` and post that the tests pass in one comment on #12280.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
