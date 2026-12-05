# Design

## Decisions

- Store `LIVE_ALLOWLIST` (14 base programs in `RUNNER_TOOLS` with source `BASE` or `DEVTOOLS`, including `setsid`, `sh`, `git`, `python`, `sleep`) and `LIVE_EXTERNAL_ALLOWLIST` (15 current external live-marked programs) as explicit `frozenset[str]` constants in `tests/support/live_marks.py`, and validate them in `tests/roadmap/test_live_allowlist.py` via AST scan of `tests/` (excluding `tests/invariants/test_hermetic_floor.py` which embeds mark strings in `pytester` source snippets).
- Enforce the allowlist inside `check_live_marks(items, *, tests_root=TESTS_ROOT)`, called from `pytest_collection_modifyitems` in `tests/conftest.py` before marker deselection. Ignore items whose `.path` is outside `tests_root` so `pytester` temporary files do not trigger `pytest.UsageError` during outer collection.
- Add `openspec_contract` marker (matching the `bwrap` contract suite pattern) deselected in default runs via `_deselect_by_marker(config, items, "openspec_contract")`, selected by `make test-openspec` with `PATH="$(CURDIR)/node_modules/.bin:$$PATH"`, and permitted by `_is_allowed_process` via `_OPENSPEC_CONTRACT_TEST` alongside existing `@pytest.mark.live("openspec")` tests.
- Supersede ADR 0007 with `docs/adr/0056-tests-double-edges-and-ratchet-programs.md`, linking `supersedes: ["0007"]` and `superseded-by: ["0056"]` bidirectionally, preserving the freezegun monotonic clock reason without "unmaintained", documenting deferred removals (`#8639`, `#8655`), and updating citations across `src/`, `tests/`, `.github/`, and `docs/`.

## Rejected alternatives

- Deriving allowlists dynamically from `RUNNER_TOOLS` at collection time: rejected because `RUNNER_TOOLS` does not distinguish approved test base programs from `DEVTOOLS` tools such as `curl` or `jq` that owner decision 4 excludes from `LIVE_ALLOWLIST`, and because explicit sets make ratchet reductions visible in diffs.
- Removing `_missing_live_binary`, external live marks, or the implicit `git` allowance in this PR: rejected because 15 external binaries and ~150 test files using `git` would break collection and tests; deferred to `#8639` and `#8655`.
- Reading the `Dockerfile` directly inside `check_live_marks` or `test_live_allowlist.py`: rejected by the 2026-11-16 rule against tests asserting committed config/build files; `test_roadmap_runner_tools.py` and `python -m devops_cli.roadmap.runner_tools` verify the image against `RUNNER_TOOLS`.
