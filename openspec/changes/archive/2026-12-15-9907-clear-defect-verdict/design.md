# Design

## Decisions
- Order current-head review records by `updated_at` (falling back to `created_at`) because `record_pr_review` edits comments in place; when both `defects` and `clean` share the latest timestamp, fail closed as `open`.
- Filter strictly to `rec.head == head_sha` so records on older heads never clear a defect on the current head.
- Read review records inside `assess_merge_readiness` via an injectable `review_records_reader` defaulting to `read_pr_review_records(..., head=head_sha)` so both `check-readiness` and `pr monitor` share one verdict without an extra `get_pull` request.
- Print `Defect: open` or `Defect: clear` with no prefix via `typer.echo` in `_render_merge_readiness`, and omit it on `defect_unread` (`defect_state is None`).

## Rejected alternatives
- Ordering by `created_at` or comment ID: rejected because editing an existing record preserves both.
- Treating unread review records as `clear`: rejected because an API failure could mask an open defect.
