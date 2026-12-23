# Design: #11104

Both counters get `anchored`, so the ratio compares two values of the same kind. The long series of the gateway gives almost the same value with both forms.

## Rejected alternatives

- **Lower the limit of 0.8.** Rejected: the error changes with the number of short Jobs, so no fixed limit corrects it.
- **Change `_counter_increase` of the dashboards also.** Rejected for this change: other specifications describe those panels.
