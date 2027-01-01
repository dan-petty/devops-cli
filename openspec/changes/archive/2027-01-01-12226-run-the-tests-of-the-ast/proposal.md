# Proposal: #12226

## Why

The hook `ast-grep-test` of `.pre-commit-config.yaml:158-163` has no `stages` line, so it gets `default_stages: [pre-commit]` (`.pre-commit-config.yaml:3`). The target `make lint` runs the stage `manual` (`Makefile:20`), and the required check `Static Analysis` runs `make lint` (`.github/workflows/ci.yml:126`). So no job of CI runs the 30 rule tests under `.ast-grep/rule-tests/`. A commit made without the Git hooks, such as a commit of a bot, or an update of ast-grep that changes the result of a rule, leaves a broken rule that no required check finds. Issue #12226.

## What Changes

- Add `stages: [pre-commit, manual]` to the hook `ast-grep-test` in `.pre-commit-config.yaml`, with a comment that gives the reason. The command, the `files` filter, `pass_filenames: false` and the `pre-commit` stage stay as they are. `make lint` and the `Static Analysis` check then run `ast-grep test --skip-snapshot-tests` over the 30 rule tests.
- Update `docs/SDLC.md`: the checks table row `ast-grep-test` gets `Yes` in the CI column, and item 3 of the list below the table says that the rule tests run in `make lint` and in CI.
- Add the requirement "The ast-grep rule tests run in the manual stage" to the capability `ci-gate-rows`, which already states the command and the file filter of the hook `ast-grep-test` (`openspec/specs/ci-gate-rows/spec.md:57`). The stage list of a hook of the static gate is the behavior that capability describes, so the change carries a spec delta. The existing requirement and its scenario stay unchanged.
- One-time check of the acceptance criteria, recorded in the text of the pull request: a rule with a wrong pattern makes `make lint` fail; the rule is restored after the check.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-gate-rows`: a new requirement states that the hook `ast-grep-test` declares the stages `[pre-commit, manual]`, so a wrong rule pattern fails the hook and `make lint` runs the rule tests.

## Impact

- `.pre-commit-config.yaml`: the hook `ast-grep-test`.
- `docs/SDLC.md`: the checks table, the Pre-Commit hardening list and item 3 of the list of the checks of `make lint`.
- `openspec/specs/ci-gate-rows/spec.md`: one added requirement after the archive of this change.
- No change to source, tests, dependencies, the `Makefile` or a workflow. `make lint` runs one more hook.

## Feasibility

**Premise verdict:** holds

Confirmed in this checkout on 2027-01-01, with pre-commit 4.7.0 and ast-grep 0.51.4 (the version of `ast-grep-cli==0.51.4` in `pyproject.toml:133`):

- `uv run --no-sync pre-commit run ast-grep-test --all-files --hook-stage manual` prints `No hook with id 'ast-grep-test' in stage 'manual'` and exits 1. `make lint` runs `pre-commit run --all-files --hook-stage manual` with no hook id, so today it runs no `ast-grep test` and prints no message about it.
- `uvx --from ast-grep-cli==0.51.4 ast-grep test --skip-snapshot-tests` prints `test result: ok. 30 passed; 0 failed;` and exits 0 in 0.18 s. There are 30 files under `.ast-grep/rule-tests/`.
- With `stages: [pre-commit, manual]` added in a temporary edit of `.pre-commit-config.yaml`, the same `pre-commit run ast-grep-test --all-files --hook-stage manual` command selects and runs the hook once, because tracked files match `files: ^(\.ast-grep/|sgconfig\.yml$)`. The temporary edit is reverted.
- With the pattern `stop_after_delay($$$)` of `.ast-grep/rules/clock-seam-deadline.yml` changed to `stop_after_delay_broken($$$)` in a temporary edit, `ast-grep test --skip-snapshot-tests` prints `FAIL clock-seam-deadline` and exits 4. A non-zero exit of the hook makes pre-commit exit 1, and so `make lint` fails. The temporary edit is reverted.
- `make lint` runs the checks of the stage `manual` (`Makefile:19-20`), and the job `Static Analysis` runs `SKIP=openspec-validate,openspec-archived,vale-test make lint` (`.github/workflows/ci.yml:126`). The hook `ast-grep-scan` beside `ast-grep-test` already has `stages: [pre-commit, pre-push, manual]` (`.pre-commit-config.yaml:156`).
- One pull request; no dependency.

## Existing Tool Considered

ast-grep, the open MIT scanner that the repository installs as the dev dependency `ast-grep-cli==0.51.4` (`pyproject.toml:133`) and that the hooks `ast-grep-scan`, `ast-grep-test` and the `constructs` row of `devops ci` already run. The issue records the alternatives check of 2026-12-31: `ast-grep test` runs the rule tests against valid and invalid snippets, and the repository already uses it. The change adds one `stages` line and builds nothing, so it deletes no internal code and has no build cost.
