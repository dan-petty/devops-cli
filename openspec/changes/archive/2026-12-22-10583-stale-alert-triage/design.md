# Design

## Decisions
- Filter live Prometheus `ALERTS` series through `incident.allowlisted_alert_labels` so `__name__` and `alertstate` never cause false diffs.
- Compare sorted lists of label dicts against the latest recorded `ALERT_LABELS_COMMENT_MARKER` comment or the incident body's `Labels:` dict.
- Mark older comments superseded by prepending `<!-- devops roadmap superseded -->` while preserving original text.
- Skip comments holding `SUPERSEDED_COMMENT_MARKER` in `item_comments.held_comments`.
- Fail closed with `error_class="ci_infra"` on Prometheus errors without posting or editing comments.

## Rejected alternatives
- Compare only `alertname`: misses firing series changes under the same alert name.
- Post a warning comment when Prometheus fails: adds noise without verified live labels.
