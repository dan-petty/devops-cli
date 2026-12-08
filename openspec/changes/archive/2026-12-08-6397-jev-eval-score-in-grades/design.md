# Design

## Decisions
- Store one JSON object per line (`{"date": ..., "model": ..., "score": ...}`) in `.data/roadmap/jev_eval_scores.jsonl` via open-append so prior runs remain intact.
- Compute the score in `jev_eval.py` via `mean_jev_score(duplicate_agreement, label_agreement)` and `jev_eval_score(model_scores)` where `label_agreement` averages agreement ratios across `type`, `priority`, `value`, and `effort`.
- Print the comparison table first in `devops roadmap eval jev`, then append the record; catch `OSError` to print a clear error and exit `1` without discarding comparison output.
- Render the `Score` column immediately after `Grade` in `render_grade_report`: two decimal places for `jev` when recorded, `none` for `jev` when empty, and `grades_none` (`-`) for all other workflows.

## Rejected alternatives
- Saving in Valkey: derived TTL storage would lose the score history.
- Showing only in `--from-shadow`: shadow runs report per-field bands and produce no single score.
