# Design

## Decisions
- Save the generated `.tfplan` for review-gated roots under `user_data_root() / CONST_TF_CONVERGE_PLAN_DIR` (outside every git checkout) so `_dirty_paths(checkout)` stays clean between the first and second runs.
- Gate the second run on `--plan-file` and `--reviewed-sha256`: normalize `sha256:` prefix and verify the file's SHA-256 digest in `converge()` before `tofu init`/`tofu apply`, then re-run `tofu show -json` and `require_allowed_counts` on that saved plan before applying.
- Keep `tf/github/dan-petty` (`dan-petty/infra`) on the single-run ADR 0046 flow and reject `--plan-file`/`--reviewed-sha256` on roots that do not require saved-plan review.
- Record the second root and saved-plan gate in ADR 0046 via a `Status History` line (`docs/adr/README.md`) so ADR 0046's frozen `body-hash` stays intact, and keep `AGENTS.md` within `CONST_AGENTS_MD_MAX_CHARS`.

## Rejected alternatives
- **Single-run converge for `tf/github/dan-petty-private`:** Rejected because agents merge `dan-petty/homelab` pull requests, so a merge is not a person approval under ADR 0046 (`docs/adr/0046-...md:52`).
- **Person-only `devops tf apply` for `tf/github/dan-petty-private`:** Rejected because `AGENTS.md` and the 2026-12-03 owner decision assign repository settings to agents via commands with a second-agent review.
- **Saving `.tfplan` inside the checkout:** Rejected because `require_checkout` (`src/devops_cli/tf/converge.py:427-439`) refuses untracked and ignored files other than `.terraform`.
