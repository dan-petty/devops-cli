# Tasks

## 1. Allow the release environment resource types in converge

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `src/devops_cli/tf/converge.py`, `tests/tf/test_converge.py`. Changes: `tests/tf/test_converge.py`, `src/devops_cli/config/constants.py`.

- [ ] 1.1 Write the failing tests first in `tests/tf/test_converge.py`, modeled on `test_counts_rule_allows_environment_and_workflow_permissions_but_refuses_delete` (`:517-542`) and `test_converge_applies_an_environment_create` (`:544-556`). Add a parametrized test over `github_repository_environment_deployment_policy` and `github_actions_environment_variable` with the addresses `'module.repository["devops-cli"].github_repository_environment_deployment_policy.release'` and `'module.repository["devops-cli"].github_actions_environment_variable.release_client_id'`: the type is in `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`; a `create` and an `update` give `refused_resources(...) == []`; a `delete` gives `[f"destroy {address}"]`; a replace (`["delete", "create"]`) holds `destroy {address}`. Add a test that a plan with one `create` of each type together gives `refused_resources(...) == []` and `counts.add == 2` and that `require_allowed_counts` does not raise. Add end-to-end tests with the `host`, `rulesets` and `run` fixtures: a plan that creates both types runs `tofu apply` once and reports `result.counts.add == 2`, and a plan that deletes either type raises `TFConvergeError` naming the address with `host.tofu("apply") == []`. On the base, the new tests fail because the allow-list lacks both types.
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py` (fails before 1.2, passes after)
- [ ] 1.2 Add `"github_actions_environment_variable"` and `"github_repository_environment_deployment_policy"` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` in `src/devops_cli/config/constants.py` in sorted order. Change no line of `src/devops_cli/tf/converge.py`; `refused_resources` keeps its delete and replace rule.
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
  - Verification: `$ uv run ruff check src/devops_cli/config/constants.py tests/tf/test_converge.py`

## 2. Document the release environment resource types

Kind: documents. Reads: `SECURITY.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`, `openspec/changes/10512-let-converge-create-the-release-branch/specs/tf-github-agent-guard/spec.md`. Changes: `SECURITY.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`.

- [ ] 2.1 Add `github_repository_environment_deployment_policy` and `github_actions_environment_variable` to the allowed resource types list of the `devops tf converge` paragraph in `SECURITY.md:91`. Add at the end of `## Status History` of `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md` the line `2026-12-18: Fact out of date: CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES includes github_repository_environment_deployment_policy and github_actions_environment_variable (#10512).` and leave the ADR body unchanged. Write the prose in ASD-STE100. The spec delta of this change names both types; do not edit `openspec/specs/tf-github-agent-guard/spec.md` by hand.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/docs/test_docs_adr_records.py`
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/10512-let-converge-create-the-release-branch/proposal.md`, `openspec/changes/10512-let-converge-create-the-release-branch/design.md`. Changes: none.

- [ ] 3.1 Run the targeted tests of the change together and validate the change.
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py tests/invariants/test_adr_records.py tests/docs/test_docs_adr_records.py`
  - Verification: `$ uv run devops openspec validate 10512-let-converge-create-the-release-branch --strict`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/tf/test_converge.py` on `main` and post in one comment on the item that the release deployment policy and environment variable cases pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
