# Tasks

## 1. The job holds promtool on PATH

Kind: other. Reads: `.github/workflows/fail-to-pass.yml`, `.github/workflows/ci.yml`, `.github/actions/devtools-commands/action.yml`. Changes: `.github/workflows/fail-to-pass.yml`.

- [x] 1.1 Add the step `Copy promtool from the devtools image` to the job `fail-to-pass` of `.github/workflows/fail-to-pass.yml`, after `Set up uv toolchain` and before `Replay changed tests against base`: `id: devtools`, `uses: ./.github/actions/devtools-commands` and `with: commands: promtool`, with a comment above it that names #2472 and the replay that the binary serves, as the comment of the shard job of `.github/workflows/ci.yml` does
  - Verification: `$ grep -n 'commands: promtool' .github/workflows/fail-to-pass.yml`
- [x] 1.2 Add the step `Put promtool on PATH` after it, with `env: BIN_DIR: ${{ steps.devtools.outputs.path }}` and `run: echo "$BIN_DIR" >> "$GITHUB_PATH"`, and set no `timeout-minutes` on either new step
  - Verification: `$ grep -n 'GITHUB_PATH' .github/workflows/fail-to-pass.yml`
- [x] 1.3 Confirm that the job keeps its `paths` filter, its `if` and its `timeout-minutes: 20`, and that the two new steps come before `Replay changed tests against base`
  - Verification: `$ awk '/name: Copy promtool/{a=NR} /name: Put promtool on PATH/{b=NR} /name: Replay changed tests/{c=NR} END{exit !(a&&a<b&&b<c)}' .github/workflows/fail-to-pass.yml`

## Criteria

- Group 1: the hooks `actionlint` and `zizmor` (`uv run pre-commit run <hook> --hook-stage manual --all-files`) exit 0 and reports no finding for `.github/workflows/fail-to-pass.yml`.
- Group 1: `uv run pytest -n 4 tests/invariants/test_workflow_contracts.py` passes, so the job keeps a limit and each step limit of the job stays under it.
- Group 1: The job `fail-to-pass` holds the two new steps in the order `Set up uv toolchain`, the copy, the `PATH` write, `Replay changed tests against base`, and it keeps its `paths` filter, its `if` and its `timeout-minutes: 20`.

## Workflow follow-up

- Pending a person: after the merge, open a fix pull request whose only proof is a changed promtool rule case and a change under `src/`, and confirm that the log of `Fail-to-Pass Check` holds no `promtool is not installed` line and that the job passes.
