# Proposal: #7388

## Why
The live proof of #4682 reads the share of alternatives checks whose first brain read answered in full or in part from `devops_cli_brain_first_reads_total`. The counter previously carried only the `row` label from `brain-sync`, so it could not distinguish `answered`, `partial` and `none` results for alternatives checks.

## What Changes
- Add `BrainFirstRead` (`answered`, `partial`, `none`) in `src/devops_cli/config/constants.py`.
- Add `first_read: BrainFirstRead` on `BrainDigest` and set it in `read_digest` (`src/devops_cli/roadmap/brain_digest.py`) before missing near items, missing tool entries or token-budget cuts are dropped.
- Emit `devops_cli_brain_first_reads_total` with `row="alternatives"` and `result=digest.first_read.value` in `src/devops_cli/roadmap/alternatives.py` whenever a check reads a configured brain index, and emit nothing when no brain is read.
- Keep the `brain-sync` counter emission in `src/devops_cli/roadmap/brain_sync.py` with `row` only and no `result` label.
- Update the `BRAIN_FIRST_READS_TOTAL` description in `src/devops_cli/telemetry/instruments.py` and regenerate `docs/TELEMETRY.md`.
- Add unit and `otlp` fake tests in `tests/roadmap/test_brain_digest.py` and `tests/roadmap/test_brain_sync.py`.

## Capabilities

### Modified Capabilities
- `project-brain/digest`: Record `devops_cli_brain_first_reads_total` with `row="alternatives"` and `result` (`answered`, `partial`, `none`) for each alternatives brain read.

## Impact
- **Users & Operators**: Prometheus queries can compute the ratio of `answered` and `partial` alternatives brain reads using `result!=""` without colliding with `brain-sync` counts.
- **Documentation**: `docs/TELEMETRY.md` documents the `row` and `result` labels and the three result values.

## Feasibility
Verified against `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/brain_digest.py`, `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/brain_sync.py`, and `tests/support/fakes/otlp.py`.

## Existing Tool Considered
The alternatives check of 2026-12-10 recorded verdict `in-use` for OpenTelemetry (`opentelemetry-sdk`, Apache-2.0). This change reuses the repository's existing OpenTelemetry counter instrument and `emit` helper with no new dependency.
