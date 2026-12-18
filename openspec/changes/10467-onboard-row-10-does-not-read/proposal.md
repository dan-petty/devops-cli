# Proposal

## Why

`devops tf converge` moves `code_quality` and `code_coverage` from the ruleset `main` to the ruleset `quality` ([ADR 0041](../../../docs/adr/0041-opentofu-holds-the-repository-settings.md), `CONST_TF_CONVERGE_MOVED_RULES`), because the OpenTofu GitHub provider cannot hold those rules. Row 10 of `devops repos onboard` reads only `main`. On a repository with Code Quality, row 10 plans to add `code_quality` back to `main`, the next converge moves it again, and the drift check reports drift in between (#10467).

## What Changes

- Row 10 reads the active ruleset `quality` of the repository and treats a moved rule as present there when `quality` is active, holds that rule, covers the same branches as `main`, and has no bypass actor. In that case row 10 plans no change to `main` for that rule.
- Row 10 keeps its current plan for a moved rule when no active `quality` ruleset holds it for the same branches with no bypass actor: it plans to add the rule to `main`.
- Row 10 identifies moved rules from `CONST_TF_CONVERGE_MOVED_RULES`, so `code_quality` and `code_coverage` share one list with `devops tf converge`.
- Row 10 keeps its existing behavior for rules that are not in `CONST_TF_CONVERGE_MOVED_RULES`.
- The row 10 output is observable through `devops repos onboard`, so the change carries a spec delta in the existing capability `repos-onboard/cli`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard/cli`: Row 10 treats a moved rule in the active `quality` ruleset as present and plans no change to `main` for it.

## Impact

- `src/devops_cli/github/onboard/settings_rows.py`: row 10 reads the `quality` ruleset and filters moved rules from the desired `main` ruleset when `quality` qualifies.
- `tests/github/onboard/test_onboard_rows.py`: offline tests that seed an active `quality` ruleset through the existing fake GitHub.
- `src/devops_cli/tf/converge.py`: existing `CONST_TF_CONVERGE_MOVED_RULES` and `quality` acceptance check are reused; no new dependency or command.
- The change fits one pull request.

## Feasibility

Premise confirmed against the repository at commit `285833f21` (version 0.375.2 in `pyproject.toml`):

- `src/devops_cli/config/constants.py:2959` defines `CONST_TF_CONVERGE_MOVED_RULES: Final[tuple[str, ...]] = ("code_quality", "code_coverage")`; `uv run python -c "from devops_cli.config.constants import CONST_TF_CONVERGE_MOVED_RULES as m; print(len(m), m)"` prints `2 ('code_quality', 'code_coverage')`.
- `src/devops_cli/tf/converge.py:338-358` `moved_rules` selects the moved rules, `:360-375` `main_body` drops them from `main`, and `:381-400` `_quality_problems` checks that `quality` is `active`, has the conditions of `main`, and has no bypass actor.
- `src/devops_cli/github/onboard/settings_rows.py:1097-1175` `ruleset_row` loops only over the baseline rulesets (`main`) and never reads `quality` nor filters `CONST_TF_CONVERGE_MOVED_RULES`.
- `tests/github/onboard/test_onboard_rows.py:1940-1980` shows the current behavior: row 10 adds `code_quality` to `main` when the template names it.

The defect exists as written, so the premise holds.

**Premise verdict:** holds

## Existing Tool Considered

No outside tool covers reading GitHub ruleset `quality` rules for row 10; the alternatives check in #10467 records verdict `none` and names no tool. The change extends existing project code with the existing `CONST_TF_CONVERGE_MOVED_RULES` constant and the `quality` ruleset acceptance check of `devops_cli.tf.converge`; it adds no library and no new component. No internal code is deleted.
