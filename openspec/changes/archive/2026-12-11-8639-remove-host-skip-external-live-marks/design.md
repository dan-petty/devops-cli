# Design: Remove the host skip and move the external live marks (#8639)

## Decisions

- **Allowlist promotion**: `curl`, `jq`, `kubectl`, `promtool`, and `ps` are `DEVTOOLS` tools in `RUNNER_TOOLS` available on devcontainer, runner image, and CI shards (`promtool` and `kubectl` copied via `.github/actions/devtools-commands` with no install step).
- **Opt-in suites**: `check_live_marks` admits `@pytest.mark.live(...)` programs on items carrying `record`, `k8s`, or `browser` so those items keep their `live` marks for `_is_allowed_process` while remaining deselected in default runs.
- **Browser CI job**: Runs `make test-browser` on stock `ubuntu-latest` (Chrome preinstalled) with `timeout-minutes: 2` and no install step.
- **OpenSpec contract suite**: `test_roadmap_stage_validate.py` and `test_onboard_openspec.py` move to `@pytest.mark.openspec_contract` and run in `make test-openspec` inside the `OpenSpec` container job.
- **Fakes and hooks**: `copier` and `pre-commit` tests use `process_fake` / `PreCommit`; duplicate `ast-grep` CSS tests are deleted because `ast-grep-scan` already enforces `css-color-literal`.
- **Host skip removal**: `_missing_live_binary` is deleted from `tests/conftest.py`; `tests/invariants/test_hermetic_floor.py` guards that only the `bwrap` capability skip remains in `pytest_collection_modifyitems`.

## Existing Tool Considered

Uses pytest markers/hooks, existing fakes in `tests/support/fakes/`, pre-commit hooks, and stock GitHub-hosted Chrome. No new tool or dependency is added.
