# Spec Delta

## REMOVED Requirements

### Requirement: Dead CSS rules removed
**Reason**: The requirement asks only that four removed class names stay absent. The search finds no other dead rule and no fault of a page.
**Migration**: None. The change that removed the rules ran the search one time as its proof.

## MODIFIED Requirements

### Requirement: CI runs the bundle check
The job of the required check `Semantic PR title` in `.github/workflows/pr-checks.yml` SHALL run `make web-ui-check` on each pull request into `main`, after its `npm ci --ignore-scripts` step. The step SHALL have no condition, no `continue-on-error` and no path filter. On a failure it SHALL write an annotation that names the bundle and `make web-ui`. No other workflow SHALL run the bundle check.

#### Scenario: Workflow syntax passes
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files` runs
- **THEN** actionlint exits 0.

#### Scenario: Workflow audit passes
- **WHEN** `uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** zizmor exits 0.

#### Scenario: Required job holds the bundle step
- **WHEN** `uv run pytest tests/invariants/test_workflow_contracts.py -k bundle` runs
- **THEN** it passes: one step of `semantic-title` runs `make web-ui-check` after the install, with no `if` and no `continue-on-error`.
- **AND** the trigger has no path filter.

#### Scenario: Stale bundle fails the required check
- **WHEN** a pull request into `main` holds a file of the bundle folder that is not the build
- **THEN** a live run of the check `Semantic PR title` fails at the step `Check the Packaged UI Bundle`, and the run shows the annotation with `make web-ui`.

#### Scenario: Equal bundle passes the required check
- **WHEN** a pull request into `main` holds the bundle that is the build, and its title is correct
- **THEN** a live run of the check `Semantic PR title` passes, and the step `Check the Packaged UI Bundle` ran.
