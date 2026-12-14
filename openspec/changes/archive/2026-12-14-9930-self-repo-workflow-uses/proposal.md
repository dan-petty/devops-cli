# Proposal: #9930

## Why

Issue #9930: the `dan-petty/github-workflows` repository template (`v0.18.0+`) renders self-repository reusable workflow calls as `uses: $/.github/workflows/publish.yml` to satisfy zizmor's `self-repository` rule. Two checks in `devops-cli` skip `./` only and treat `$/` as an unpinned remote GitHub Action, blocking template updates such as #9815.

## What Changes

- `src/devops_cli/research/workflow_pins.py`: skip `$/` self-repository workflow references alongside `./` in `_component`.
- `tests/research/test_inventory.py`: add a regression test verifying that `uses: $/.github/workflows/publish.yml` and `uses: ./.github/actions/local` produce no inventory pin.
- `tests/invariants/test_workflow_contracts.py`: skip `$/` alongside `./` in `test_every_remote_action_is_pinned_to_a_commit_sha`.
- The change fits one pull request and modifies `research-inventory` because `devops research inventory` drops the false-positive action pin.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `research-inventory`: `workflow_pins` treats `$/` self-repository workflow references as local and emits no component for them.

## Impact

- `devops research inventory` no longer reports an unversioned `action` component for `uses: $/.github/workflows/...`.
- Workflow contract checks accept self-repository `$/` calls rendered by `dan-petty/github-workflows`.

## Feasibility

Confirmed on 2026-12-14 on `origin/main` (`6a0dfd31c`):

- `src/devops_cli/research/workflow_pins.py:47` checks `if uses.startswith("./"):` only.
- `tests/invariants/test_workflow_contracts.py:326` checks `if not ref.startswith("./")` only.
- GitHub Actions run `49284765330` on #9815 failed both `test_every_pin_of_the_repository_has_a_line_and_a_version_or_a_constraint` and `test_every_remote_action_is_pinned_to_a_commit_sha` on `$/.github/workflows/publish.yml`.

## Existing Tool Considered

GitHub Actions and zizmor define the `$/` self-repository workflow syntax. `workflow_pins.py` already parses workflow YAML with PyYAML (`YAML_SAFE_LOADER`); updating the local-prefix tuple requires no new dependency and deletes no internal code.
