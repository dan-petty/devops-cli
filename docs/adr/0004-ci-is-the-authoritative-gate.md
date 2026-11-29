---
status: superseded
date: 2026-10-06
decision-makers: [owner]
superseded-by: ["0043"]
amended-by: ["0012", "0014"]
body-hash: fae44bdc24524ff918dade771ea2649baa1e525a40f0cfb1703b0ebfded9f513
---

# CI is the authoritative quality gate for merges into release and main

Pull requests merging into `release/*` or `main` must pass automated CI checks to ensure code quality and prevent broken code from landing. The repository uses GitHub repository rulesets that require two checks: `Static Analysis` and `Tests & Coverage`. Strict mode (`strict_required_status_checks_policy: true`) is enabled on both rulesets, requiring pull request branches to be up to date with their base branch before merging. When branches are updated by unattended automation, `.github/workflows/update-prs.yml` runs `devops pr update --dispatch-ci` to dispatch `ci.yml` on the updated head branch; `actions: write` is held only by that job, guarded by the workflow permission allowlist invariant in `tests/test_architectural_invariants.py`. The private key of the roadmap's GitHub App ([ADR 0015](0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md)) is kept strictly inside the Kubernetes cluster Secret (`devops-cli` in namespace `devops`, key `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`) and the workstation keyring, never in GitHub Actions secrets, ensuring the privileged key lives in only one place in the cluster. On the release ruleset, `do_not_enforce_on_create: true` is configured so that branch creation pushes remain unblocked.

Under owner decision D6, AI Scan for pull requests is disabled (`pr_scan: disabled`), and automatic Copilot code review runs on pull requests into `main` only (`review_on_push: false`) to keep LLM token costs bounded. Read back the AI Scan setting with `gh api repos/dan-petty/devops-cli/code-scanning/ai-scan` (`{"pr_scan":"disabled"}`). Read back the Copilot code review setting with `gh api repos/dan-petty/devops-cli/rulesets/21466414 --jq '.rules[]|select(.type=="copilot_code_review").parameters'`. Re-reviews on release pull requests are requested on purpose by a person, with `devops pr copilot-pass`, which holds each release pull request to `release_copilot_passes` in `.github/roadmap.toml` (default 2, the pass when it opens included) and requests none once they are spent (#1345). As an accepted trade-off, item pull requests merged into the release branch after the release pull request opens get no automatic Copilot pass.

## Considered Options

- **Pasting test logs into pull request comments (#704)**: rejected because check run details and artifacts are already authoritative in GitHub Actions; pasting test logs into pull request comments adds clutter, risks credential leakage, and bloats comment history.
- **Per-check scoping / granular matrix required checks (#405)**: rejected because binding rulesets to individual matrix jobs or internal test partitions creates high coupling and breaks whenever runner topologies or matrix dimensions change; top-level aggregating jobs (`Static Analysis` and `Tests & Coverage`) provide a stable, decoupled contract.
- **Mandatory test selection gating (#406)**: rejected; test selection stays advisory rather than acting as a gating constraint, ensuring full test suites run authoritatively on merge gates to prevent untested regressions.

## Consequences

- The `Static Analysis` and `Tests & Coverage` job names are pinned and cannot be altered without coordinating changes to repository rulesets.
- Merges into `release/*` and `main` cannot proceed with failing or missing CI runs, binding unattended roadmap merges.
- Classic branch protection is deprecated in favor of rulesets; `.github/branch-protection.yml` is removed while `devops gh branch-protection` remains scoped to classic protection.

## Status History

Amended on 2026-10-24 by [ADR 0014](0014-required-checks-gate-the-merge-and-the-pre-push-hook-runs-the-fast-static-checks.md). Only the `main` ruleset remains. It requires `Static Analysis`, `Tests & Coverage` and `Semantic PR title`, with no strict up-to-date policy and no merge queue. No workflow `update-prs.yml` exists (#1217). The release pull request starts only the jobs of the checks that the ruleset reads (#4637), and its `Tests & Coverage` reads the test run of `main` (#4639). It shows these checks for each new `main`, so its status shows a defect that two pull requests make together. Copilot reviews a pull request only when a person requests it. The pre-push hook runs only the fast static checks, and the required checks are the gate.
2026-11-29: Superseded by ADR 0043.
