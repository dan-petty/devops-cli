# Design

## Decisions
- One predicate, `starts_with_onboard_marker`, in the store module. `is_onboarding_issue` and `_find_open_onboarding_issue` both call it, so the listing and the row cannot disagree again.

## Rejected alternatives
- Match the marker on the first line only: a body with leading blank lines then fails the test of `is_onboarding_issue`, and the two rules differ.
