# Design

## Context

`_probe_retention_and_config` (`src/devops_cli/roadmap/project_review/self_improvement.py:433-478`) makes three reads: the Prometheus lowest timestamp, the ConfigMap change count and the Loki retention probe. Each read catches `DevOpsCLIError` with `pass` (`self_improvement.py:453-454`, `:467-468`, `:476-477`). The function returns `(prom_lowest_ts, configmap_changes, loki_probe_ok)`, with `configmap_changes` initialized to 0 (`self_improvement.py:444`).

`evaluate_self_improvement` passes the count to `_evaluate_all_effect_rows` (`self_improvement.py:853-866`), which passes it to `compute_item_range` (`self_improvement.py:729`). `_commit_confounder_counts` adds the `config changed` flag when the count is above 0 (`src/devops_cli/roadmap/project_review/item_ranges.py:256-262`). The review adds the `live-configmap` row when `configmap_changes > 0` (`self_improvement.py:875`). `SelfImprovementReview` has no field for probe errors (`src/devops_cli/roadmap/project_review/data.py:487-552`), and `_self_improvement_subsections` renders no such table (`src/devops_cli/roadmap/project_review/page.py:906-999`).

## Goals / Non-Goals

**Goals:**

- Record each failed probe read with its probe name and reason in the review data.
- Use `None` as the failed measurement so a failure is distinct from a measured 0.
- Show the probe errors in the self-improvement section.

**Non-Goals:**

- Retry a failed probe or abort the review.
- Change the other swallowed errors outside `_probe_retention_and_config`, such as `self_improvement.py:545-546` and `:850-851`.
- Change the catalog facts or their `error` handling in `dispatch.py`.

## Decisions

### D1. Return a structured probe result with error entries

Add a frozen `ProbeResult` dataclass in `self_improvement.py` with `prom_lowest_ts`, `configmap_changes`, `loki_probe_ok` and `errors: list[dict[str, JsonValue]]`. Each error entry has the three keys the issue asks for: `{"status": "error", "probe": <name>, "message": <reason>}`. The probe names are `prometheus` for the lowest timestamp, `configmap` for the change count and `loki` for the Loki probe.

The message is the first line of `str(error).strip()`, with the exception class name as fallback when the text is empty. This matches `_first_line` in `dispatch.py:437-439` and keeps one reason per error entry. A failed read appends one entry and the function continues with the other reads, so the review still holds its other probes and sections, as the catalog dispatcher does (`dispatch.py:560-576`).

### D2. Set a failed ConfigMap count to `None` and guard downstream use

Initialize `configmap_changes: int | None = 0` only for a successful read. The ConfigMap `except DevOpsCLIError` branch sets it to `None` and appends the `configmap` error entry. A successful reply with a scalar sets the rounded count, and a successful reply with no series keeps 0, as at `self_improvement.py:463-466`; the task changes only the failed-read case.

`_evaluate_all_effect_rows` and `compute_item_range` accept `config_changes: int | None`. `_commit_confounder_counts` (`item_ranges.py:256-262`) adds `config changed` only when the count is not `None` and is above 0. `evaluate_self_improvement` adds the `live-configmap` row only when `configmap_changes is not None and configmap_changes > 0` (`self_improvement.py:875`). A failed ConfigMap read therefore adds no false 0 row and no false confounder flag; its reason is in `probe_errors`.

### D3. Store probe errors in `SelfImprovementReview`

Add `probe_errors: list[dict[str, JsonValue]]` with `default_factory=list` to `SelfImprovementReview` (`data.py:487`). `evaluate_self_improvement` fills it from the probe result (`self_improvement.py:805` and the review constructor at `:900-918`). An expired review (`_expired_self_improvement`, `self_improvement.py:396-430`) sends no probes and keeps the empty default.

`write_review` writes the JSON Schema from `ReviewData.model_json_schema()` each time (`data.py:744-746`), so no committed schema file needs an edit.

### D4. Render a `Probe errors` subsection

In `_self_improvement_subsections` (`page.py:906-999`), add a table entry for `si.probe_errors` with title `Probe errors` when the list is not empty. `_clean_table_columns_and_rows` (`page.py:365-401`) turns the `status`, `probe` and `message` keys into the columns. With an empty list the subsection is absent, matching the existing condition that renders a subsection only when it has rows or a note (`page.py:988-989`).

### D5. Update the review document

Add one sentence to the review bullet in `docs/ROADMAP_WORKFLOW.md:410`: a failed self-improvement probe records an error entry with its reason and a `None` measurement instead of a default value. `uv run devops docs check` verifies the document.

## Rejected alternatives

- **Raise the first `DevOpsCLIError`.** It aborts `evaluate_self_improvement` at `self_improvement.py:805`, before the grade, coverage, usage and effect reads at `self_improvement.py:808-866`. One failed probe would hide every other self-improvement result, while the catalog dispatcher keeps reading other facts after a failed read (`dispatch.py:560-576`).
- **Keep the 0 default.** It is the defect: `self_improvement.py:444` makes a failed read indistinguishable from a measured 0, and the issue reproduction shows 0 config changes with no error.
- **Log a warning only.** The review data has no field for the failure (`data.py:487-552`), so the rendered report would still show the default values. The issue expects the report to record an error with its reason, as catalog facts do (`dispatch.py:19`, `dispatch.py:560-576`).
- **Use a boolean `ok` flag.** A flag would not hold the reason or name the failed probe; the issue expects an error entry with `status`, probe name and message, and the section test asserts all three.

## Risks / Trade-offs

- **A failed ConfigMap read now drops the `config changed` confounder flag.** This is intentional: the count is unknown, so the review does not claim either a config change or no config change. The `probe_errors` table shows why.
- **The review JSON grows one field.** `SelfImprovementReview` is pre-1.0 data with no compatibility promise, and the field default lets older `data.json` files load. `write_review` regenerates `data.schema.json`.

## Migration Plan

1. Merge the change. No data or manifest migration is needed.
2. Existing stored `data.json` files load with an empty `probe_errors` list. New reviews write the error entries.
3. Rollback is a revert of the commit; the old build returns to dropping failed probe reads.
