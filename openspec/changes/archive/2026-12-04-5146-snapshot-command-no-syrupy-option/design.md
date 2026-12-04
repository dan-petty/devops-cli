# Design

## Decisions
- Document `uv run pytest <test-file> --snapshot-update` in `docs/TESTING.md` and state explicitly that syrupy locks the amber snapshot file by itself when `pytest-xdist` distributes work.
- Remove `--snapshot-file-lock`, the obsolete requirement sentence, and the stale `syrupy/issues/1237` citation.

## Rejected alternatives
- Recommending `--snapshot-file-lock-timeout` or `-n 0` as default in the general rule was rejected because `syrupy` enables the amber file lock automatically under `pytest-xdist` without extra flags.
