# Proposal: Propose pass-through entries for unregistered groups (#7622)

## Why

The CLI usage-error ranking can propose a pass-through entry only for a command group that names an executable. `devops_cli.core.passthrough.REGISTRY` holds per-verb entries for `gh` and `openspec`, and it holds no group-to-tool map for eight external tool groups (`k8s`, `kustomize`, `tf`, `uv`, `test`, `pipeline`, `docker sign`, and `docker verify`). An unknown command under any of these groups gets no pass-through proposal at any error count.

## What Changes

- Add `GROUP_TOOLS` in `src/devops_cli/core/passthrough.py` next to `REGISTRY`, mapping each of the eight external tool command groups to the executable it mirrors (`kubectl`, `kustomize`, `tofu`, `uv`, `pytest`, `dagger`, `cosign`).
- Update `src/devops_cli/telemetry/usage_error_report.py` to read `GROUP_TOOLS` from `devops_cli.core.passthrough` at call time, classify unknown commands under mapped groups as `passthrough_candidate`, and record the mapped tool name in `suggestion`.
- Keep `devops ci`, the root aliases `lint` and `format`, and `tui` out of `GROUP_TOOLS` so groups without an external tool receive no pass-through proposal.
- Add unit tests in `tests/core/test_passthrough.py` and `tests/telemetry/test_usage_error_report.py`.

## Existing Tool Considered

The alternatives check of 2026-12-10 on #7622 recorded verdict `none` with no tool found. Six searches found no open tool that maps `devops` command groups to external executables or emits pass-through proposals from usage-error counts. Written cost to build: about 40,000 tokens and 3 hours.

## Impact

- Affected specs: `tool-passthrough-registry`, `usage-error-ranking`
- Affected code: `src/devops_cli/core/passthrough.py`, `src/devops_cli/telemetry/usage_error_report.py`
- Affected tests: `tests/core/test_passthrough.py`, `tests/telemetry/test_usage_error_report.py`
