# Spec Delta

## ADDED Requirements

### Requirement: Row 10 treats a moved rule in quality as present
Row 10 of `devops repos onboard` SHALL treat a moved rule as present in `main` when the active ruleset `quality` holds that rule for the same branches as `main` and has no bypass actor, and SHALL plan no change to `main` for that rule.

#### Scenario: Quality ruleset holds code_quality
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_quality`, covers the same branches as `main`, and has no bypass actor
- **THEN** row 10 plans no change to the `main` ruleset

### Requirement: Row 10 adds a moved rule when quality lacks it
Row 10 SHALL plan to add a moved rule to `main` when no active ruleset `quality` holds that rule for the same branches as `main`.

#### Scenario: Quality ruleset lacks code_quality
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that lacks `code_quality`
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

### Requirement: Row 10 refuses a quality ruleset that does not qualify
Row 10 SHALL NOT treat a moved rule as present when the `quality` ruleset is inactive, covers branches other than those of `main`, or has a bypass actor.

#### Scenario: Quality ruleset has a bypass actor
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_quality`, covers the same branches as `main`, and has a bypass actor
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

#### Scenario: Quality ruleset is inactive
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an inactive `quality` ruleset that holds `code_quality`, covers the same branches as `main`, and has no bypass actor
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

#### Scenario: Quality ruleset covers different branches
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_quality`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_quality`, covers branches other than those of `main`, and has no bypass actor
- **THEN** row 10 plans to add `code_quality` to the `main` ruleset

### Requirement: Row 10 covers each rule that converge moves
Row 10 SHALL apply the `quality` presence check to each rule that `devops tf converge` moves from `main` to `quality`, which includes `code_quality` and `code_coverage`.

#### Scenario: Quality ruleset holds code_coverage
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with `code_coverage`, a live `main` ruleset without it, and an active `quality` ruleset that holds `code_coverage` for the same branches as `main` with no bypass actor
- **THEN** row 10 plans no change to the `main` ruleset for `code_coverage`

### Requirement: Row 10 keeps its behavior for rules that are not moved
Row 10 SHALL keep its existing `main` ruleset behavior for each rule that `devops tf converge` does not move to `quality`.

#### Scenario: Non-moved rule missing from main
- **WHEN** an offline test in `tests/github/onboard/test_onboard_rows.py` gives row 10 a baseline `main` ruleset with a rule that is not moved to `quality`, and the live `main` ruleset lacks that rule and a qualifying `quality` ruleset holds another rule
- **THEN** row 10 plans to add the non-moved rule to the `main` ruleset
