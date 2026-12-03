# Proposal: #7157

## Why

The alternatives census fixture (`tests/fixtures/roadmap/alternatives_census.json`) records bare words in `deployed_words`, obsolete paths (`src/devops_cli/tools_lock/tools.lock`), and cluster manifests moved to `dan-petty/homelab` and `dan-petty/infra` (#7157). Under the structured-reference rule of #6442, bare words mark no tool, so the old floor of 55 fails on `origin/main` (`3a671b50b`), where 40 of the 58 previously used census tools hold an SBOM entry, `deps.dev` link, or structured deployed reference.

## What Changes

- Re-record `tests/fixtures/roadmap/alternatives_census.json` at commit `3a671b50b` with the current `DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS`, the live SBOM package URLs, `deployed_files` holding only real structured reference lines from the repository (removing `deployed_words`), and a `target` flag marking the 40 measured target tools.
- Update `test_the_census_tools_in_use_give_in_use_with_no_model_call` in `tests/roadmap/test_roadmap_alternatives_project_facts.py` to materialize `deployed_files`, assert no `deployed_words` key remains, and assert `in-use` for every tool of the 40-item target set against the owner-approved constant `_CENSUS_FLOOR = 40`.
- Update the `The census` scenario of `roadmap-alternatives` (`openspec/specs/roadmap-alternatives/spec.md`) to state the owner-approved floor of 40 over the 40 target tools.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-alternatives`: update `#### Scenario: The census` under `### Requirement: A tool in use gives in-use with no proposal` to state the 40-tool target set and owner-approved floor of 40.

## Impact

- Test fixture and test suite: `tests/fixtures/roadmap/alternatives_census.json` and `tests/roadmap/test_roadmap_alternatives_project_facts.py`.
- Spec: `openspec/specs/roadmap-alternatives/spec.md`.
- Unblocks #6442 (`Plans #6442`), which changes `Inventory.uses` to match only structured references.
- No production code under `src/` changes.

## Feasibility

The premise holds at `origin/main` (`3a671b50b`):

- `DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS` in `src/devops_cli/config/defaults.py:1060` names `k8s`, `tf`, `.devcontainer`, `src/devops_cli/config/commands.py`, `src/devops_cli/roadmap/runner_tools.py`, and `src/devops_cli/infra/ansible_facts.py`.
- Replaying the 97 census items of `tests/fixtures/roadmap/alternatives_census.json` against the live SBOM (454 PURLs), recorded `deps.dev` links, and structured references at `3a671b50b` matches 40 of the 58 `used: true` items (`34` via SBOM/`deps.dev`, plus `#3217`, `#3324`, `#4011`, `#4076`, `#4368`, and `#4401` via `.devcontainer/image/devcontainer.json`, `src/devops_cli/config/commands.py`, and `src/devops_cli/roadmap/runner_tools.py`).
- The owner approved `_CENSUS_FLOOR = 40` in a comment on #7157 (`https://github.com/dan-petty/devops-cli/issues/7157#issuecomment-7388227264`).
- `uv run pytest tests/roadmap/test_roadmap_alternatives_project_facts.py -k census` passes both before and after #6442.

## Existing Tool Considered

`pytest` (`pkg:pypi/pytest`) runs the census replay and `openspec` (`pkg:npm/%40fission-ai/openspec`) archives the spec delta; both are already in the SBOM. No external tool builds a repository-specific test fixture; no production code is added.

## Dependencies

None.
