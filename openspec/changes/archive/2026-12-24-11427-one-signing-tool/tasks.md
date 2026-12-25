# Tasks

## 1. Remove the two commands

Kind: behavior. Changes: `src/devops_cli/commands/docker.py`, `src/devops_cli/docker/`, `src/devops_cli/models/`, `src/devops_cli/exceptions/`, `src/devops_cli/config/`, `src/devops_cli/core/passthrough.py`, `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/lang/en/errors.py`, and their tests.

- [x] 1.1 `devops docker sign` and `devops docker verify` do not exist, and `test_docker_has_no_signature_command` passes
  - Verification: `$ uv run pytest -n 0 tests/commands/test_docker.py -k no_signature_command`
- [x] 1.2 The MCP tools, plans, models, errors, constants and tests of the two commands are deleted
  - Verification: `$ ! git grep -n -i -E 'cosign|docker_sign|docker_verify' -- src tests ':!tests/module_durations.json'`
- [x] 1.3 The snapshot of the MCP tools loses `docker_sign` and `docker_verify` and no other tool
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp tests/core/test_passthrough.py tests/commands/test_docker_dry_run.py tests/telemetry/test_usage_error_report.py`

## 2. Sign each image with one action

Kind: workflow. Changes: `.github/workflows/publish.yml`, `tests/invariants/test_workflow_contracts.py`.

- [x] 2.1 `publish.yml` signs the `devcontainer` image with the pin of `release-image.yml`
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- [x] 2.2 The contract test of the attestations reads `actions/attest`, and fails when `publish.yml` uses the wrapper
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_workflow_contracts.py -k attest`

## 3. Correct the documents

Kind: documents. Changes: `SECURITY.md`, `docs/`.

- [x] 3.1 Rule 12 of `SECURITY.md` names no deleted tool, and `devops docs generate` wrote the command and tool pages
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the first release that holds this change, run the `gh attestation verify` command of the section `Signer of each image` of `RELEASE_CYCLE.md`. It exits 0 for the `devcontainer` image. Post the result in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
