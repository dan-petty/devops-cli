# Design

## Decisions

- Change `IgnoreExpiryEntry.is_urgent` to `return self.days_left <= _URGENT_DAYS` and keep `IgnoreExpiryReport.exit_code` returning `1 if any(entry.is_urgent for entry in self.entries) else 0`. Ended entries (`days_left < 0`) already satisfy `days_left <= _URGENT_DAYS` while entries 2 or 3 days away keep `is_urgent == False` and `exit_code == 0`.
- Keep `#8749` scanner-filtering behavior intact so `--scanner bandit` reads zero Trivy ignore entries and exits `0`.

## Rejected alternatives

- Separate property check in `exit_code` without updating `is_urgent`: rejected because `is_urgent` / JSON `"urgent"` field represents whether an ignore entry requires immediate action (ending within 1 day or already ended).
