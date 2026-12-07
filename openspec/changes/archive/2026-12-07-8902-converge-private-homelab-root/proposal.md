# Proposal: #8902

## Why
`dan-petty/homelab#643` adds the private OpenTofu root `tf/github/dan-petty-private` in `dan-petty/homelab` (per ADR 0041 section 1). Today `devops tf converge` accepts only `tf/github/dan-petty` of `dan-petty/infra` (`CONST_TF_CONVERGE_ROOTS`), `devops tf apply` refuses agents on `tf/github` roots, and ADR 0046 holds only while a person merges pull requests—whereas agents merge pull requests in `dan-petty/homelab` (#8902).

## What Changes
- Add `"tf/github/dan-petty-private": "dan-petty/homelab"` to `CONST_TF_CONVERGE_ROOTS` and mark it in `CONST_TF_CONVERGE_REVIEW_REQUIRED_ROOTS`.
- Add the two-step saved-plan review gate to `devops tf converge` for `tf/github/dan-petty-private`:
  - First run (no `--plan-file` / `--reviewed-sha256`): runs preflight, rule move, `tofu init`, `tofu plan -out <plan_file>`, `tofu show -json`, counts check, prints counts, planned changes, saved plan path, and SHA-256, then stops without applying.
  - Second run (`--plan-file <path> --reviewed-sha256 <sha256>`): runs preflight, verifies the saved plan file SHA-256 matches the reviewed digest, re-checks counts via `tofu show -json`, runs `tofu apply <plan_file>`, and runs the drift check.
- Update `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md` (Status History), `SECURITY.md`, and `AGENTS.md` to name `tf/github/dan-petty-private` and its saved-plan gate, and regenerate `docs/commands/tf.md`.

## Capabilities
- `tf-github-agent-guard`: Extend `devops tf converge` to accept `tf/github/dan-petty-private` from a clean `dan-petty/homelab` checkout and enforce the saved-plan SHA-256 review gate.

## Impact
- `src/devops_cli/config/constants.py`, `src/devops_cli/tf/converge.py`, `src/devops_cli/commands/tf.py`
- `src/devops_cli/lang/en/{errors,messages,help}.py`, `docs/commands/tf.md`
- `tests/tf/test_converge.py`, `docs/adr/0046-...md`, `SECURITY.md`, `AGENTS.md`
- Fits one pull request.

## Feasibility
Confirmed against the codebase and `dan-petty/homelab#643`:
- `src/devops_cli/config/constants.py:2749` defines `CONST_TF_CONVERGE_ROOTS = {"tf/github/dan-petty": "dan-petty/infra"}`.
- `tests/tf/test_converge.py:969` explicitly lists `"tf/github/dan-petty-private"` as refused.
- `build_tf_plan_cmd(..., out=...)` and `build_tf_apply_cmd(..., plan_file=...)` (`src/devops_cli/tf/tf_plans.py:50,94`) already support OpenTofu's `-out` saved-plan workflow (`https://opentofu.org/docs/cli/commands/plan/`).

## Existing Tool Considered
OpenTofu (`tofu plan -out`, `tofu show -json`, `tofu apply <planfile>`) and `hashlib.sha256` from the Python standard library. No new tool or dependency is introduced.
