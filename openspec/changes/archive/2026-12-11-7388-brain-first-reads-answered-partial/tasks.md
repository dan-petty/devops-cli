# Tasks: #7388

## 1. Constants and Digest Classification
- [x] 1.1 Add `BrainFirstRead` (`ANSWERED`, `PARTIAL`, `NONE`) to `src/devops_cli/config/constants.py`.
- [x] 1.2 Add `first_read` to `BrainDigest` and classify `answered`, `partial` and `none` in `read_digest` (`src/devops_cli/roadmap/brain_digest.py`).

## 2. Telemetry and Docs
- [x] 2.1 Emit `BRAIN_FIRST_READS_TOTAL` with `row="alternatives"` and `result=digest.first_read.value` in `src/devops_cli/roadmap/alternatives.py` when `brain is not None`.
- [x] 2.2 Update `BRAIN_FIRST_READS_TOTAL` in `src/devops_cli/telemetry/instruments.py` and regenerate `docs/TELEMETRY.md`.

## 3. Tests and Verification
- [x] 3.1 Add unit and `otlp` fake tests in `tests/roadmap/test_brain_digest.py` and `tests/roadmap/test_brain_sync.py`.
- [x] 3.2 Run `devops docs check`, `ruff`, `mypy`, and `pytest`.
