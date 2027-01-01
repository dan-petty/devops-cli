# Design

## Context

See `proposal.md` Why. The constraint is the stage list of the hook `ast-grep-test`: pre-commit gives a hook the stages of its own `stages` line, else the `default_stages: [pre-commit]` of `.pre-commit-config.yaml:3`. `make lint` runs only the stage `manual` (`Makefile:20`), and the `Static Analysis` check runs `make lint` (`.github/workflows/ci.yml:126`). The hook has `files: ^(\.ast-grep/|sgconfig\.yml$)` and `pass_filenames: false` (`.pre-commit-config.yaml:162-163`), so in a run over all files it runs once, because the tracked files of `.ast-grep/` match the filter.

## Goals / Non-Goals

**Goals:**
- The hook `ast-grep-test` runs in the stage `manual`, so `make lint` and the `Static Analysis` check run the rule tests.
- The hook stays in the stage `pre-commit`, so a commit that changes `.ast-grep/` or `sgconfig.yml` still runs the rule tests at once.
- `docs/SDLC.md` states where the check runs.

**Non-Goals:**
- No change to the rule tests, the `files` filter, the command of the hook, the `Makefile` or a workflow.
- The hook does not go to the stage `pre-push`.
- No new test. The hook is a config file, and the repository rule for a config file is a validator command and a live check, not a test that reads the file (`openspec/config.yaml`, specs rule). The proof of the acceptance criteria is `make lint` and the one-time check with a broken rule in the pull request.

## Decisions

- **Stages `[pre-commit, manual]`.** This keeps the check at the commit and adds the stage that `make lint` and `Static Analysis` run, the same shape as the `ast-grep-scan` hook beside it except for `pre-push` (`.pre-commit-config.yaml:156`). `uv run --no-sync ast-grep test --skip-snapshot-tests` measures 0.18 s over 30 tests on this checkout, so the hook adds no wait to CI.
- **A comment on the hook gives the reason.** The repository writes the reason beside each `stages` line in `.pre-commit-config.yaml` (for example `.pre-commit-config.yaml:21-25`), so a later edit does not remove the stage again.
- **`docs/SDLC.md` gets `Yes` in the CI column of the `ast-grep-test` row, and item 3 of the list says that the rule tests run in `make lint`.** Item 3 today says that the hook runs only at a commit that changes `.ast-grep/` or `sgconfig.yml` (`docs/SDLC.md:176`), which is the wrong statement that the issue names. The `Push` column stays `-`.

## Rejected alternatives

- **Keep the hook as it is (no `stages` line).** `uv run --no-sync pre-commit run ast-grep-test --all-files --hook-stage manual` prints `No hook with id 'ast-grep-test' in stage 'manual'` and exits 1, and `make lint` runs all hooks of the stage with no hook id, so it runs no rule test and prints no message. The required check then passes over a broken rule.
- **Stages `[pre-commit, pre-push, manual]`, as `ast-grep-scan` has (`.pre-commit-config.yaml:156`).** A hook of the stage `pre-push` must run under coreutils `timeout`, else `tests/invariants/test_workflow_contracts.py:386` (`test_the_pre_push_hooks_end_before_the_agent_shell_limit`) fails: `_pre_push_overrun` returns each hook of the stage that has no `timeout <n>` in its entry (`tests/invariants/test_workflow_contracts.py:382`). The entry of `ast-grep-test` has no `timeout` (`.pre-commit-config.yaml:160`). The stage `pre-push` is also no CI gate, and the rule tests are not under the `timeout` budget of a push (`docs/SDLC.md:170`).
- **Add `manual` to `default_stages`.** That moves every hook that has no `stages` line into `make lint`, which is not the change the issue asks for, and the comment at `.pre-commit-config.yaml:21-25` records that `default_stages` is the base of the manifests.

## Risks / Trade-offs

- [The hook runs an extra program in `make lint`.] → Measured 0.18 s for `ast-grep test --skip-snapshot-tests` with ast-grep 0.51.4 over 30 tests; the hook runs once per `make lint`, not once per file, because `pass_filenames: false`.
- [`docs/SDLC.md` keeps a stale statement in another list.] → The Pre-Commit hardening bullet at `docs/SDLC.md:166` says the rule tests run when `.ast-grep/` or `sgconfig.yml` changes, which stays true at a commit; the task updates the table row, item 3 and the list of the hooks of the stage `manual` (`docs/SDLC.md:168`) so the document agrees with the hook.
