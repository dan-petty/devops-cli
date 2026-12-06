# Design

## Context

See `proposal.md` for the motivation. The state that shapes the approach:

- The hook `ruff-check` runs `timeout 10 env UV_MALWARE_CHECK=0 uv run --no-sync ruff check --config pyproject.toml --fix` (`.pre-commit-config.yaml:94`), in the stages `pre-commit`, `pre-push` and `manual`. `make lint` and the job `Static Analysis` run that hook. `RUF100` is in the `select` list of `[tool.ruff.lint]`, and `--fix` is on.
- `[tool.ruff.lint.per-file-ignores]` of `pyproject.toml:232` holds 124 entries, one for each file that had a hit when #8409 selected the rules, with only the rules that the file had.
- The Ruff scanner of `devops review` builds `ruff check --output-format=sarif --extend-select=BLE001 ...` (`src/devops_cli/security/ruff.py:182-191`). Ruff reads the `per-file-ignores` of the tree of the scan.
- The gates: `coverage report` checks `fail_under = 85` over the whole tree, and the `Changed-Line Coverage` step of the job `Tests & Coverage` runs `uv run coverage xml` and then `uv run diff-cover .data/coverage.xml --compare-branch=origin/<base> --config-file pyproject.toml` with `fail_under = 90` (`.github/workflows/ci.yml:343-358`).
- The tools are the pins of `uv.lock`: Ruff 0.17.6, coverage 7.18.0, diff-cover 12.0.0, Bandit 1.9.4.

## Goals / Non-Goals

**Goals:**

- A new swallowed error fails the hook and appears in the advisory of `devops review` in each of the 122 files.
- A `# noqa` whose hit is gone fails the hook, and its `--fix` removes it.
- The `Changed-Line Coverage` step of the pull request passes at 90 %, although its changed lines are comments only.

**Non-Goals:**

- No change of the 269 sites themselves: no narrower `except`, no new log record.
- No statement changes under `src/`, no new command and no new message.
- No new test. `docs/TESTING.md:215` says that no coverage rule and no Fail-to-Pass rule asks for a test of a manifest or a config value.

## Decisions

- **One `# noqa` on each current hit, written by Ruff.** `uv run ruff check --config pyproject.toml --add-noqa --select BLE001,S110,S112 src tests` writes 269 directives, one per line: `# noqa: BLE001`, or `# noqa: BLE001, S110` on a line with both. The line carries no reason, because the hit predates the rule. The table must go first: with an entry in place, Ruff reports nothing in that file and writes no directive.
- **The exclusion of a comment-only line lives in `[tool.coverage.report] exclude_also`,** with the pattern `# noqa: (BLE001|S110|S112)(, (BLE001|S110|S112))*$`. Coverage applies the key to the report and to the XML that diff-cover reads, so the whole-tree figure and the changed-line figure read one definition. The pattern matches a `# noqa` that holds only these codes and no reason, the form that Ruff writes. It does not match the reason form `# noqa: BLE001 — <reason>`, which `CONTRIBUTING.md` allows, so a broad catch that has a reason stays measured. `exclude_also` adds the pattern to the defaults of coverage (`pragma: no cover`, a body of `...` and `if TYPE_CHECKING:`), so the existing markers keep their effect.
- **`[tool.diff_cover]` keeps `fail_under = 90` and loses its `exclude_lines` list.** diff-cover 12.0.0 reads no such key (see `## Rejected alternatives`), so its patterns applied to nothing: the list is a second, dead definition of the same exclusion, and its removal narrows no measurement.
- **`.bandit` keeps the skips of B110 and B112, and its paragraph names the `# noqa` instead of the table.** Bandit reads no `# noqa`, and it skips a rule only in all files or on one line with `# nosec`, so without the skips it reports the 37 sites of `src/` that Ruff's `S110` and `S112` hold.
- **One line needs one comment, not two.** `uv run ruff check --add-noqa` appends its directive to the comment of `tests/roadmap/test_roadmap_decision_step.py:124` and gives `# the test asserts on the error that the call raised  # noqa: BLE001`. The implement step writes one comment instead: `# noqa: BLE001 — the test asserts on the error that the call raised`, as the existing line `src/devops_cli/roadmap/attempt_evaluation.py:350` does.
- **The rule of `CONTRIBUTING.md` reads with the mechanism.** A broad catch that has a reason carries `# noqa` and the reason on its line. A new hit carries none, so the hook refuses it. `RUF100` reports a `# noqa` whose hit is gone, and the `--fix` of the hook removes it and the text after it.
- **The implement step measures the counts again after a rebase,** because 18 open pull requests of the snapshot in the plan run edit at least one of the 122 files. It runs `--add-noqa` again, and it runs `ruff check` over `src tests` to confirm that no stale `# noqa` is left.

## Risks / Trade-offs

- The floor of the tree loses 631 statements from its measurement: the 247 lines and the 384 statements of their handlers, 0.38 % of the 167,032 statements of `src/`. Most of them are uncovered today, so the figure rises a little. The value of the floor stays 85.
- A later change inside a handler that carries such a `# noqa` is measured by neither gate, because coverage leaves the block out of the report and of the XML. The handler of a new broad catch that carries a reason, or no `# noqa`, stays measured. A new `# noqa` with no reason is outside the measurement, and the rule asks for a reason on such a line, so a reader sees it.
- The figure of the `Changed-Line Coverage` step before the change is unverified, because the plan run holds no coverage data of the tree. The exclusion makes the figure unnecessary: the step counts no changed line that the report does not measure. The implement step reads the `coverage-xml` artifact of the pull request if the step fails, and that artifact names each changed line that stays.
- The 269 comments touch 122 files, so a rebase onto a branch that edits one of them conflicts. The resolution is one more `--add-noqa` run over the rebased tree, which writes the directive of a new hit and leaves the rest.

## Rejected alternatives

- **`exclude_lines` in `[tool.diff_cover]`, the mechanism of the issue body.** diff-cover 12.0.0 reads no such key: `grep -rn "exclude_lines"` over its package prints nothing, its `[tool.diff_cover]` keys are the arguments of `diff_cover_tool.py` (`exclude`, `include`, `fail-under`, `compare-branch`, `ignore-whitespace`), and a probe repository with `[tool.diff_cover] exclude_lines = ["z = 3", "return z"]` over one changed uncovered line reports `a.py (33.3%): Missing lines 6-7`, the same as with no such key. Its `measured_lines` come from the `<line>` nodes of the XML alone (`report_generator.py:37`), so the exclusion belongs to coverage.
- **A second coverage configuration file for `coverage xml` only, so the floor keeps the handlers in view.** It repeats `[tool.coverage.run] data_file`, `parallel` and `branch` and `[tool.coverage.xml] output` of `pyproject.toml`, and no test may assert a config value (`docs/TESTING.md:215`), so the two copies drift with nothing to catch it. The measured cost of the one-entry exclusion is 631 statements, 0.38 %.
- **`# pragma: no cover` on each handler.** It claims that no test can enter the handler, it adds 269 more comments, and the `Changed-Line Coverage` step lists each added pragma for the reviewer. `exclude_also` reaches the same lines through the `# noqa` that the change already writes, in one config entry.
- **Split the work by package, the fallback of the issue body.** Each part changes the same kind of line, an `except` line whose handler no test enters, so each part falls under 90 % and no part passes the gate.
- **Keep the table and add a check that counts a new hit in a listed file.** That is the `swallowed-failures` ratchet of #1347 that #8127 deleted, custom code where a standard tool holds the rule (AGENTS.md rule 3), and Ruff reports no count per file.
- **A file-level `# ruff: noqa: BLE001` in each of the 122 files.** It is the table in another form: a new swallowed error in such a file fails no check, which is the gap that the change closes.
- **Remove the skips B110 and B112 from `.bandit`.** `uv run bandit -r src -t B110,B112 --severity-level low -f json` reports 28 B110 and 9 B112, and Bandit reads no `# noqa`, so the `bandit-src` hook would fail on 37 sites.
- **A `# nosec` on each of those 37 lines, beside the `# noqa`.** It doubles the comment of each site and repeats a rule that Ruff's `S110` and `S112` hold, for a finding that a reader of the diff already sees.
