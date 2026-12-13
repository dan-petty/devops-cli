---
status: accepted
date: 2026-11-29
decision-makers: [owner]
issue: 5237
tracker: 5233
supersedes: ["0004", "0014"]
body-hash: 58d1f3dcda523132d5fc82ed05e4e41570dc2e0b81eb5de590a7e08b60de8a9c
---

# Required checks and main ruleset gate merges

## Context and Problem Statement

ADR 0004 and ADR 0014 describe retired artifacts (`update-prs.yml`, `release/*` rulesets, strict up-to-date branch checks, `copilot-pass`) and split the merge-gate rules across amended prose and four Status History notes. Consolidating the live rules into one MADR 4 record keeps CI gate rules accurate and frees alternatives token budget (`#5049`).

## Decision Drivers

- A single-owner repository lacks GitHub merge queues, so strict up-to-date rules would invalidate open pull requests on every merge.
- Shared workstation CPU load slows full local `devops ci` runs before a push; GitHub-hosted runners provide consistent timing.
- Bursts of merges previously cancelled half of push and release test runs (`#4639`).

## Considered Options

- **Aggregate required checks (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`) on `main`, fast pre-push checks, and one test run per merge**: chosen.
- **Pasting test logs into pull request comments (`#704`)**: rejected, because GitHub Actions check runs hold logs without secret-leak risk or clutter.
- **Granular matrix shard required checks (`#405`)**: rejected, because shard counts and matrix names change while aggregate jobs keep a stable contract.
- **Mandatory test-selection gating (`#406`)**: rejected, because full suites on the merge gate catch cross-module regressions selection misses.
- **Full `uv run devops ci` in the pre-push hook**: rejected, because shared-host contention caused 9-70 minute delays and cached 1 in 186 runs across rebases.
- **Fast checks plus changed tests in pre-push**: rejected, because shared modules trigger over 100 test modules (`#2086`).
- **GitHub merge queue**: rejected, because user-owned repositories lack merge queues.
- **Strict up-to-date required checks**: rejected, because every merge invalidates all open branches; `Tests on Main` surfaces two-PR skew on the release pull request.
- **Full shard runs on both `main` pushes and release pull requests (`#4639`)**: rejected, because bursts cancelled ~50% of runs; one push run per commit avoids waste.
- **Reading the newest passing `main` run instead of the base commit's run**: rejected, because an older commit hides defects in the newest merge.
- **Automatic Copilot code review on pull requests**: rejected, because reviews run only when requested to bound token spend.
- **Replacing `devops gh branch-protection` with a ruleset/OpenTofu read in this record**: deferred until `#7756` ships the read-only ruleset check.

## Decision Outcome

Chosen option: "Aggregate required checks (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`) on `main`, fast pre-push checks, and one test run per merge", because CI enforces every `--check` gate without local host contention or redundant test runs.

- **Live `main` ruleset (`21466414`).** Enforced with empty `bypass_actors` across its rules (`deletion`, `non_fast_forward`, squash-only `pull_request` with review-thread resolution, `code_scanning` CodeQL thresholds, `code_quality` warnings, `code_coverage` 90% minimum / 5% max drop, and `required_status_checks`). `required_status_checks` sets `strict_required_status_checks_policy: false` and requires `Static Analysis`, `Tests & Coverage`, and `Semantic PR title`, bound to the GitHub Actions app (owner decision 3 of 2026-11-12).
- **One test run per merge and release-PR skew (`#4639`).** Pushes to `main` key concurrency by commit SHA so no merge cancels a test run. On `release-please--*` pull requests (`always-update: true`), `Tests on Main` waits for the base `main` commit's run instead of re-running shards, surfacing cross-PR breakages before release.
- **AI Scan and Copilot review.** PR AI Scan stays off (`pr_scan: disabled`; verify via `gh api repos/dan-petty/devops-cli/code-scanning/ai-scan`), and Copilot reviews run only on explicit human request (`review_on_push: false`).
- **Pre-push and CI boundary.** Pre-push runs fast static checks (`ruff`, workflow checks on workflow changes, `branch-current`, `domain`, `constructs`, `swallowed-failures`, `deps`, `uv-check`). Full `uv run devops ci` runs manually; remote CI runs `--check` (`AGENTS.md` rule 5 and `docs/TESTING.md` hold the CI duration target and 360 s alarm limit).

### Consequences

- Good, because all active merge-gate rules reside in one concise record aligned with live GitHub settings and workflows.
- Good, because pushes stay fast while `Static Analysis` and `Tests & Coverage` still block broken code before merge.
- Bad, because non-strict checks allow two compatible PRs to conflict post-merge until the release PR fails `Tests on Main`.

### Confirmation

`tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/invariants/test_workflow_contracts.py`, `tests/roadmap/test_roadmap_adr.py`, and `tests/roadmap/test_roadmap_alternatives.py`.

## More Information

- App key placement: [SECURITY.md rule 18](../../SECURITY.md#zero-trust-security--egress-safety-principles).
- Timing targets and workflow contract: `AGENTS.md` rule 5, `docs/TESTING.md`, `docs/SDLC.md`.
- Tracking issues: `#5237`, `#5233`, `#4639`, `#7756`.

## Status History

2026-11-29: Supersedes ADR 0004 and ADR 0014 (#5237).

2026-12-04: Fact out of date: pre-commit hooks, `make lint` and `make test` replace the `devops ci` rows and the pre-push list, and ruleset `quality` holds `code_quality` and `code_coverage` (#8127, #8164).

2026-12-05: Fact out of date: `devops gh branch-protection` is removed; the OpenTofu root `tf/github/dan-petty`, onboard row 10 and the `repos-drift` Job read the ruleset (#5329).

2026-12-11: Fact out of date: `OpenSpec` is a required check on `main` alongside `Static Analysis`, `Tests & Coverage`, and `Semantic PR title` (#8137).

2026-12-13: Fact out of date: the body names 3 required checks, and the ruleset requires 4. The branch gate on Argo is a pre-merge check, not a required one (#9756).
