# Tasks

## 1. The probe records failed reads with `None` measurements

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/self_improvement.py`, `src/devops_cli/roadmap/project_review/data.py`, `src/devops_cli/roadmap/project_review/item_ranges.py`, `tests/roadmap/project_review/test_self_improvement_config_changes.py`, `tests/roadmap/project_review/test_item_ranges.py`. Changes: `tests/roadmap/project_review/test_self_improvement_probe_errors.py` (new), `tests/roadmap/project_review/test_item_ranges.py`, `src/devops_cli/roadmap/project_review/self_improvement.py`, `src/devops_cli/roadmap/project_review/data.py`, `src/devops_cli/roadmap/project_review/item_ranges.py`.

- [x] 1.1 In the new `tests/roadmap/project_review/test_self_improvement_probe_errors.py`, write failing tests against `_probe_retention_and_config` with fake query functions and a `ReviewWindow`, `Reads` and `ProjectNamespaces(names=("devops",))`: a Prometheus retention query that raises `DevOpsCLIError("prometheus down")` gives an error entry with status `error`, probe `prometheus` and message `prometheus down`, and `prom_lowest_ts is None`; a ConfigMap query that raises `DevOpsCLIError("configmap denied")` after the retention query succeeds gives an error entry with status `error`, probe `configmap`, message `configmap denied` and `configmap_changes is None`; a Loki query that raises `DevOpsCLIError("loki down")` gives an error entry with status `error`, probe `loki`, message `loki down` and `loki_probe_ok is None`; successful queries give the timestamp, count `2` and Loki value with an empty error list. Add a test that `evaluate_self_improvement` stores a `configmap` probe error in `review.probe_errors`, adds no `live-configmap` row, and that `compute_item_range(config_changes=None)` adds no `config changed` flag; add the last case to `tests/roadmap/project_review/test_item_ranges.py`. On the base, all new tests fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py tests/roadmap/project_review/test_item_ranges.py` (fails before 1.2 and passes after)
- [x] 1.2 In `src/devops_cli/roadmap/project_review/self_improvement.py`, replace the three `except DevOpsCLIError: pass` handlers at lines 453-454, 467-468 and 476-477 with error entries. Add a frozen `ProbeResult` with `prom_lowest_ts`, `configmap_changes: int | None`, `loki_probe_ok` and `errors: list[dict[str, JsonValue]]`; each entry holds `{"status": "error", "probe": <name>, "message": <first line of str(error)>}` with probe names `prometheus`, `configmap` and `loki`. Initialize `configmap_changes` to `0` and set it to `None` in the ConfigMap error handler. Return `ProbeResult` from `_probe_retention_and_config` and read it in `evaluate_self_improvement`. Add `probe_errors: list[dict[str, JsonValue]]` with `default_factory=list` to `SelfImprovementReview` in `src/devops_cli/roadmap/project_review/data.py:487`, set it in the review constructor at `self_improvement.py:900`, and guard the `live-configmap` row at `self_improvement.py:875` with `is not None`. In `src/devops_cli/roadmap/project_review/item_ranges.py`, change `_commit_confounder_counts` and `compute_item_range` to accept `config_changes: int | None` and add the `config changed` flag only when the value is not `None` and above 0.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py tests/roadmap/project_review/test_item_ranges.py`
  - Verification: `$ uv run mypy --python-version 3.15 --strict src/devops_cli/roadmap/project_review/self_improvement.py src/devops_cli/roadmap/project_review/data.py src/devops_cli/roadmap/project_review/item_ranges.py`

## 2. The section renders the probe errors

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/page.py`, `tests/roadmap/project_review/test_review_page.py`, `tests/roadmap/project_review/test_self_improvement_probe_errors.py`. Changes: `tests/roadmap/project_review/test_self_improvement_probe_errors.py`, `src/devops_cli/roadmap/project_review/page.py`.

- [x] 2.1 Add failing tests to `tests/roadmap/project_review/test_self_improvement_probe_errors.py`: `render_review_page` from `ReviewData` with `SelfImprovementReview(probe_errors=[{"status": "error", "probe": "prometheus", "message": "prometheus down"}])` holds a `Probe errors` table with `error`, `prometheus` and `prometheus down`; the same render with `probe_errors=[]` holds no `Probe errors` table.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py` (fails before 2.2 and passes after)
- [x] 2.2 In `_self_improvement_subsections` at `src/devops_cli/roadmap/project_review/page.py:906-999`, add a `Probe errors` entry to `specs` for `si.probe_errors` before the `Job grades` entry, so the table renders only when the list is not empty and has the `status`, `probe` and `message` columns from `_clean_table_columns_and_rows`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py tests/roadmap/project_review/test_review_page.py`

## 3. The review document describes probe errors

Kind: documents. Reads: `docs/ROADMAP_WORKFLOW.md`. Changes: `docs/ROADMAP_WORKFLOW.md`.

- [x] 3.1 In the `devops roadmap review run` bullet at `docs/ROADMAP_WORKFLOW.md:410`, after the sentence on ConfigMap changes, add a sentence that a failed self-improvement probe records an error entry with its reason and a `None` measurement, and adds no default 0 measurement.
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [x] 4.1 Run the targeted tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py tests/roadmap/project_review/test_item_ranges.py tests/roadmap/project_review/test_review_page.py tests/roadmap/project_review/test_review_budget.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10908-a-failed-self-improvement-probe-reads --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10908-a-failed-self-improvement-probe-reads` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/project_review/test_self_improvement_probe_errors.py` on `origin/main`, and post in one comment on #10908 that the Prometheus, ConfigMap and Loki error tests pass, a failed ConfigMap read has count `None` with no `live-configmap` row, and the section renders the `Probe errors` table.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
