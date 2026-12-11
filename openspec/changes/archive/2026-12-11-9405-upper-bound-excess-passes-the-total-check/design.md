# Design

## Decisions
- Compare the gateway spend with the billed `usage` for each model, with the existing floor of 0.01 USD and the tolerance of the command. It keeps the guard for a model that the gateway does not record, and it accepts the ceiling of an upper-bound price.
- The names of the `model` label of the gateway and of the Activity rows are the same on 2026-12-10 (`deepseek/deepseek-v4.1-flash` and `deepseek/deepseek-v4.1-flash-1017`). A model with a different name on each side fails twice, which is the signal that the names no longer match.
- `within_tolerance` stays the field of the gateway check, and means that each model passes it. `models_within_band` stays the field of the configured price. The total `difference_percent` is still shown, but it gates nothing.

## Rejected alternatives
- Subtract the upper-bound excess from the gateway total: on 2026-12-10 it still fails at -11.9% because of the counter-drop gap.
- A one-sided total check: an upper-bound excess can hide a model that the gateway does not record.
- Fix the counter drops in this change: the cause is unknown, so a follow-up issue holds that gap.
