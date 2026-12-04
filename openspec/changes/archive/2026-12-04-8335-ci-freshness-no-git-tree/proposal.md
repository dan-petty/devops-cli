# Proposal

## Why

The Renovate CronJob of the homelab runs the container `freshness` with `devops ci freshness --report /report/renovate-report.json` in `/home/devops`, a folder with no git work tree. The command prints `/home/devops is not in a git work tree.` and exits 1 (#8335). A failed container fails the Job, and the Job retries: Job `renovate-29939057` made 7 pods, each with a full Renovate run, and no freshness gauge reached the collector.

The cause is the group callback `all_checks` in `src/devops_cli/commands/ci.py`. It resolves the gate root for each subcommand that is not in `_SUBCOMMANDS_WITHOUT_GATE_ROOT`, and that set holds only `job-time`. `freshness` reads one report file and needs no checkout.

## What Changes

- `_SUBCOMMANDS_WITHOUT_GATE_ROOT` in `src/devops_cli/commands/ci.py` holds `freshness` next to `job-time`.
- The spec `ci-freshness` gets the requirement "Runs without a checkout".
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-freshness`: the added requirement "Runs without a checkout".

## Impact

- Code: `src/devops_cli/commands/ci.py`.
- Tests: `tests/commands/test_ci_freshness.py`.
- The command reads the same report and emits the same gauges. It no longer stops outside a git work tree. The change reaches the cluster after a release and the image bump of the `freshness` container in the homelab repository.

## Feasibility

- A Renovate pod of the live cluster showed the failure: `kubectl logs renovate-29939057-lg2s7 -n devops -c freshness` printed `/home/devops is not in a git work tree.`, and the container `renovate` of the same pod exited 0.
- The failure repeats offline: from a folder outside git, the new test in `tests/commands/test_ci_freshness.py` fails on the base with the same message and passes with the change.
- The line that stops is `_get_project_root()` in `src/devops_cli/commands/ci.py`, called from `all_checks` for each subcommand outside `_SUBCOMMANDS_WITHOUT_GATE_ROOT`.
- The issue can be built as written.

## Existing Tool Considered

No tool applies: the change adds one word to an existing set. The cost is about 3,000 tokens and 5 minutes.
