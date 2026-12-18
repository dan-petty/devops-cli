# Tasks

## 1. Retry the dependency sync in the shared toolchain action

Kind: other. Reads: `.github/actions/setup-toolchain/action.yml`, `openspec/changes/10616-incident-on-required-check-openspec/design.md`. Changes: `.github/actions/setup-toolchain/action.yml`.

- [ ] 1.1 In the step `Synchronize dependencies` of `.github/actions/setup-toolchain/action.yml`, replace `uv sync --locked "$@"` with the loop of design D1: try at most 3 times, pause 10 seconds between attempts, and exit 1 after the third failed attempt. Keep the existing argument construction, the step environment with `UV_MALWARE_CHECK: "1"`, the inputs and the step name.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`

## Workflow follow-up

- Pending an agent: run `uv run devops gh api 'repos/dan-petty/devops-cli/commits/main/check-runs?check_name=OpenSpec&per_page=1' --jq '.check_runs[0] | "\(.name) \(.status) \(.conclusion) \(.head_sha[0:7])"'` and post the result in one comment on the item, confirming that the latest `OpenSpec` check on `main` concluded `success`.
