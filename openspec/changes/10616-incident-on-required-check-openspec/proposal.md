# Proposal: #10616

## Why

#10616 records a failed `OpenSpec` required check on `main` at commit `e95283e`. In the tree of `e95283e`, every command of that check passes: `openspec validate --all --strict` prints `Totals: 558 passed, 0 failed (558 items)`, `openspec validate --archived` prints `Totals: 3040 passed, 0 failed (3040 items)`, `make test-openspec` prints `6 passed, 16 deselected`, and `vale test .vale` prints `14 passed, 0 failed`. The same commands pass at the current default branch. The failure came from the environment that runs the check before or around those commands, not from a validation defect in the tree. The `OpenSpec` job calls `.github/actions/setup-toolchain` at `.github/workflows/ci.yml:158`. That action runs `uv sync --locked` with `UV_MALWARE_CHECK: "1"` (`.github/actions/setup-toolchain/action.yml:71-87`). `pyproject.toml:400-405` records that a failed `api.osv.dev` lookup stops `uv` and that `uv` has no setting for a longer retry or a warning. A single transient lookup or download failure therefore fails the required check while the tree is valid.

## What Changes

- Change the `Synchronize dependencies` step of `.github/actions/setup-toolchain/action.yml` to try `uv sync --locked "$@"` up to 3 times, with a 10-second pause between attempts, and to exit non-zero after the last failed attempt. Keep `UV_MALWARE_CHECK: "1"`, `COMPILE_BYTECODE` and `DEPENDENCY_GROUP` unchanged, so the malware check still runs and a persistent failure still fails the job.
- The action has 15 `uses:` callers in 10 workflow files (`grep -rn 'uses: \./\.github/actions/setup-toolchain' .github/workflows | wc -l` prints 15; `grep -rl` prints 10 files). The change applies to each caller and keeps their inputs and outputs unchanged.
- The install step now retries a failed dependency sync and keeps the malware check on in each attempt, so the change carries a spec delta for `uv-malware-check`. No `devops` command, option, message, manifest or Service behavior changes.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `uv-malware-check`: the CI install step retries a failed dependency sync up to 3 times and keeps the malware check on.

## Impact

- Changed workflow code: `.github/actions/setup-toolchain/action.yml`.
- New spec delta: `openspec/changes/10616-incident-on-required-check-openspec/specs/uv-malware-check/spec.md`.
- No source, test, document, manifest or dependency change.
- The retry adds at most 20 seconds to a job whose dependency sync fails on all 3 attempts. A successful sync keeps its present time.

## Feasibility

**Premise verdict:** holds

- `git show -s --format='%H %ci %s' e95283e` prints `e95283e115b5330d25848db4170e4cba3b2dafe4 2026-12-18 13:04:26 -0700 fix(k8s): retry an init container that exits 75 (#10609)`, and `git merge-base --is-ancestor e95283e origin/main` exits 0.
- In the tree of `e95283e`, `openspec validate --all --strict` exits 0 with `Totals: 558 passed, 0 failed (558 items)`. `openspec validate --archived` exits 0 with `Totals: 3040 passed, 0 failed (3040 items)`. `make test-openspec` exits 0 with `6 passed, 16 deselected in 12.08s`. `vale test .vale` exits 0 with `14 passed, 0 failed`. The same commands pass on `origin/main` at `9979ac829b22479afb7cacfa7bafc42ad2f5f5bf`.
- The issue's acceptance criterion names `uv run devops openspec validate --strict`. That command is not the command of the required check; it exits 0 with `Nothing to validate. Try one of: openspec validate --all ...`. The `OpenSpec` job runs `openspec validate --all --strict`, `openspec validate --archived`, `make test-openspec` and the `vale-test` hook (`.github/workflows/ci.yml:163-186`).
- The action file at `e95283e` and at `origin/main` has the same SHA-256 digest. `pyproject.toml:400-405` names the transient OSV lookup failure, and the archived change folder `openspec/changes/archive/2026-11-18-4881-an-osv-lookup-error-of-uv-stops-a-gate-command/proposal.md` records the observed error and that the same command passed a minute later.
- The issue body holds no failed step log, so the plan does not claim that the OSV lookup was the exact failed step. See the open question in `design.md`.
- One pull request. No dependency.

## Existing Tool Considered

The alternatives check in the issue body found no open tool that diagnoses or repairs a failed required check. `uv` (Apache-2.0, maintained, pinned at `0.13.17` in `.github/actions/setup-toolchain/action.yml:56`) runs the malware check and has no documented setting that turns an OSV lookup error into a warning or lengthens its retry (`pyproject.toml:400-405`; upstream issue `https://github.com/astral-sh/uv/issues/23537`). A third-party retry action would add a new remote action dependency for one shell loop. This change builds that loop in the action: about 10 lines, an estimated 1,500 tokens to build and keep, and under 15 minutes elapsed. Internal code deleted: none.
