# Proposal: Batch OpenSpec delta reads in one Node process (#10006)

## Why

The hourly `project-review` pod hits the 480 s child timeout (`DEFAULT_PROJECT_REVIEW_TIMEOUT_SECONDS`) on high-volume weeks such as `2026-W46` (440 archived spec changes) and `2026-W47`. Tempo traces show `_shown` in `src/devops_cli/roadmap/project_review/openspec_read.py` starts one `openspec show` Node.js process for each archived change; on the 1-CPU pod, each Node start takes ~3.1 s (~340–410 s total), pushing the child past 480 s.

## What Changes

- Add `BIN_NODE` to `src/devops_cli/config/commands.py`.
- Update `_shown` in `src/devops_cli/roadmap/project_review/openspec_read.py` to load `JsonConverter` from the pinned `@fission-ai/openspec` package resolved via `PATH` and convert all archived changes in one `node` process.
- Keep the existing per-change `openspec show` pool as a fallback when `node` or the `JsonConverter` module is not present, or if the batch process exits non-zero or writes invalid JSON.
- Add unit tests in `tests/roadmap/project_review/test_review_openspec.py` covering single-process batch parsing, unread change reporting, PATH-only module resolution, and CLI fallback.

## Impact

- Reduces OpenSpec delta reading for 440 archived changes from ~340 s (1-CPU pod) to <2 s while using the pinned `@fission-ai/openspec` parser directly (no custom markdown parser).
- Closes #10006.
