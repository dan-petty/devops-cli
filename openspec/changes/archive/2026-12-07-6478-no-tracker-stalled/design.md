# Design

## Decisions

### The definition changes in is_stalled

`is_stalled` is the one definition of a stalled item, so the tracker rule goes there. The gauge and the alert follow.

### A parent with only closed sub-issues stays checked

`Item.is_tracker` is false for such a parent (#8226), so the rule changes nothing for it.

## Rejected alternatives

- A tracker filter in `get_item_age_metrics` only. Rejected: the definition would then differ between callers.
- Count a tracker as stalled when it has no open sub-issue. Rejected: it is no tracker then, and `is_tracker` already says so.
