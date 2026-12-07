# Proposal: #8958

## Why
`classify_failure` maps check names without `test`, `coverage`, or `pytest` (and without matching log lines) to the default `ci_infra` class with action `retry`. As a result, a failed `Fail-to-Pass Check` stops a pull request as `ci_infra` (`retry`) instead of triggering the `test` repair path via a fix-checks Job.

## What Changes
- Include `re.escape(CONST_FAIL_TO_PASS_CHECK_NAME)` in `_CHECK_NAMES`'s `FailureClass.TEST` rule in `src/devops_cli/roadmap/failure.py` (keeping the leading `CI_INFRA` rule first so `Test Job Duration` stays `ci_infra`).
- Add regression test case `check-name-fail-to-pass` in `tests/roadmap/test_roadmap_failure.py` and `test_the_fix_unit_takes_a_failed_fail_to_pass_check` in `tests/roadmap/steps/test_roadmap_due_steps.py`.
- Document the `Fail-to-Pass Check` scenario in `openspec/specs/roadmap-failure-taxonomy/spec.md`.

## Capabilities
- `roadmap-failure-taxonomy`: Classify `Fail-to-Pass Check` under `FailureClass.TEST` when its check name has no overriding log rule.

## Impact
Watch and fix-checks evaluation classifies `Fail-to-Pass Check` failures as `test`, allowing `fix_checks_check` and `due_steps` to dispatch a fix-checks repair Job instead of retrying as infrastructure.

## Feasibility
Confirmed against `src/devops_cli/roadmap/failure.py:375-383`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/steps/watch.py`, and live `classify_failure(FailureEvidence(check='Fail-to-Pass Check'))` returning `ci_infra retry` on main.

## Existing Tool Considered
No external library applies. Extends the existing regex rule table `_CHECK_NAMES` in `src/devops_cli/roadmap/failure.py` using `CONST_FAIL_TO_PASS_CHECK_NAME`. Estimated cost: minimal (~10 lines of code and tests).
