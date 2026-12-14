## ADDED Requirements

### Requirement: An open item older than the issue lead time p85 counts as aging in its phase
`get_item_age_metrics` SHALL compute the 7-day completed-issue lead time p85 from `store.items()` without sending any new GitHub request, count each open item whose age from `created_at` is above p85 as aging in its phase, and emit `devops_cli_roadmap_aging_items` by `repo` and `phase`. When the last 7 days hold no completed issue, `aging_count` MUST be `None` and the round MUST emit no `devops_cli_roadmap_aging_items` series.

#### Scenario: Open items above and below the 7-day p85
- **WHEN** `get_item_age_metrics` runs over a store whose completed issues of the last 7 days have lead times of 1 h to 20 h (p85 = 17 h), with one open item created 18 h ago in `ready` and one created 16 h ago in `new`
- **THEN** `ready` has `aging_count` 1, `new` has `aging_count` 0, and `_emit_item_phases` emits `devops_cli_roadmap_aging_items` with those values and `repo` and `phase` labels

#### Scenario: No completed issue in the last 7 days
- **WHEN** `get_item_age_metrics` runs over a store with open items and no issue closed as `completed` in the last 7 days
- **THEN** each `ItemPhaseMetric` has `aging_count` set to `None` and `_emit_item_phases` emits no `devops_cli_roadmap_aging_items` series
