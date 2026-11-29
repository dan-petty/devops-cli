# Design

## Decisions
- Parse `.github/labels.yml` via `labels_from_yaml` when present on the default branch (falling back to live `/repos/{repo}/labels` when absent so repositories without `.github/labels.yml` still derive scopes) and strip `_TEMPLATE_SCOPES` (`ci`, `deps`, `docs`) in `derive_answers`.
- Add `AnswerEntry` and `answer_sources` alongside `render_answers` so existing `render_answers` callers keep receiving a plain `dict[str, Any]`, while `render_report` prints `  - <name>: <value> (source: <source>)` above the rows.

## Rejected alternatives
- Dropping `/repos/{repo}/labels` fallback completely: would break repositories that have labels on GitHub before committing `.github/labels.yml`.
- Stopping when an explicit `--release-type` differs from `release-please-config.json`: contradicts the merged `Flag overrides derived answer` requirement from #7406.
