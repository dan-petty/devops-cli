# Proposal: #8416

## Why

#8409 selected Ruff's `BLE001`, `S110` and `S112`, and turned them off in the files that had a hit
with `[tool.ruff.lint.per-file-ignores]` of `pyproject.toml`. That table is a baseline that Ruff
cannot check. It holds 124 entries: 107 files of `src/` and 17 files of `tests/`. The listed files
of `src/` hold 72,104 of its 370,938 lines, 19.4 %. Three gaps follow.

- A new swallowed error in a listed file fails no check. A module with `try: ...` and
  `except Exception: pass` piped to
  `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/github/secrets.py -`
  reports `S110` only, and
  `uv run ruff check --no-cache --extend-select=BLE001 src/devops_cli/github/secrets.py` reports
  "All checks passed!". The `swallowed-failures` ratchet of #1347 refused a new hit in each of
  those files, and #8127 deleted it.
- The advisory of `devops review` adds `BLE001` with `--extend-select`
  (`CONST_DEFAULT_REVIEW_ADVISORY_RULES`, `src/devops_cli/security/ruff.py`). Ruff reads the table
  of the tree, so the advisory reports no new blind `except` in a listed file.
- Ruff warns about no entry that matches no file and no hit, so a stale entry stays until a
  person removes it. The table already holds two such entries.
  `src/devops_cli/ai/review/pipeline.py` logs its error with `exc_info=True`, so `BLE001` has no
  hit there, and `src/devops_cli/k8s/informer.py` is gone, so a new file at that path gets the
  three rules off.

A `# noqa` on each line closes the three gaps. A new hit carries no `# noqa`, so the hook and the
advisory report it in each file. `RUF100` is selected, so Ruff reports a `# noqa` whose hit is
gone, and the `--fix` of the hook removes it. #8416.

## What Changes

- The comment above `[tool.ruff.lint.per-file-ignores]` and the table go from `pyproject.toml`:
  124 entries. The comment of `[tool.ruff.lint]` no longer says that a table lists the files that
  have a hit.
- Each line that has a hit of `BLE001`, `S110` or `S112` carries a `# noqa` with the codes that it
  has: 269 lines, 247 in `src/` and 22 in `tests/`, in 122 files.
  `uv run ruff check --config pyproject.toml --add-noqa --select BLE001,S110,S112 src tests`
  writes them, one directive per line.
- `[tool.coverage.report]` gets `exclude_also = ["# noqa: (BLE001|S110|S112)(, (BLE001|S110|S112))*$"]`. Coverage then
  leaves out each such line and the block that it opens, so `coverage report` and the
  `.data/coverage.xml` of the `Changed-Line Coverage` step hold no line whose only change is that
  comment, and the step counts no changed line that the report does not measure. 631 statements of
  `src/` leave the measurement: the 247 lines and the 384 statements of their handlers, 0.38 % of
  the 167,032 statements of `src/`.
- `[tool.diff_cover]` keeps `fail_under = 90` and loses its `exclude_lines` list, which diff-cover
  12.0.0 never reads (see Feasibility).
- `CONTRIBUTING.md`, `docs/TESTING.md` and `.bandit` name the `# noqa` and no longer name the
  table. `.bandit` keeps the skips of B110 and B112: Bandit reads no `# noqa`, and without the
  skips it reports the 37 sites of `src/`.
- The capability `check-definitions` MODIFIES "Ruff refuses a new swallowed error". The capability
  `ci-coverage-reports` ADDS "The coverage report leaves out a line that carries a noqa". The
  change carries a delta: a contributor observes a new refusal from the hook `ruff-check`, a
  reviewer observes a new finding from the advisory of `devops review`, and the
  `Changed-Line Coverage` step measures a new set of lines.
- The change adds no test. `docs/TESTING.md` says that no test asserts a value of a config file,
  and no test reads the table today.
- The change fits one pull request. The table must go before the `--add-noqa` run, so the table
  and the 269 comments change together, and one run writes every comment.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `check-definitions`: MODIFIES "Ruff refuses a new swallowed error", so the hook applies the three
  rules to each file with a `# noqa` on each old hit and no `per-file-ignores` entry, `RUF100`
  reports a stale `# noqa`, and the advisory of `devops review` reports a new blind `except` in a
  formerly listed file.
- `ci-coverage-reports`: ADDS "The coverage report leaves out a line that carries a noqa", so
  `[tool.coverage.report] exclude_also` holds the pattern and the `Changed-Line Coverage` step
  counts no changed line that carries it.

## Impact

- Config: `pyproject.toml`, in `[tool.ruff.lint]`, `[tool.coverage.report]` and
  `[tool.diff_cover]`.
- Source comments: 269 lines in 122 files, 247 of them in `src/` and 22 in `tests/`. No statement
  changes, so `mypy`, `bandit`, `ast-grep` and the tests read the same code.
- Documents: `CONTRIBUTING.md`, `docs/TESTING.md` and `.bandit`.
- The hook `ruff-check` (stages `pre-commit`, `pre-push` and `manual`), `make lint`, the job
  `Static Analysis` and the advisory of `devops review` refuse or report a new swallowed error in
  each of the 122 files.
- The floor of the tree keeps `fail_under = 85`. Its measurement loses 631 statements (0.38 %),
  and most of them are uncovered today, so its figure rises a little.
- The changed-line gate keeps `fail_under = 90`. A later change inside a handler whose `# noqa`
  holds only the codes is measured by neither gate, because coverage leaves the block out. The
  handler of a new broad catch that carries a reason, or no `# noqa`, stays measured.
- Overlap: 18 open pull requests of the snapshot in the plan run edit at least one of the 122
  files. The run of `--add-noqa` after a rebase writes the `# noqa` of a line that another change
  adds, and `RUF100` reports one whose hit another change removes.
- No dependency, no command, no option and no message changes. `uv run devops docs generate` is
  not needed: the `QUALITY_LIMITS` table of `CONTRIBUTING.md` reads two `fail_under` values, and
  both stay.

## Feasibility

The premise holds on `origin/main` at bd7d48524, with Ruff 0.17.6, coverage 7.18.0, diff-cover
12.0.0 and Bandit 1.9.4, the pins of `uv.lock`.

- `uv run ruff check --config pyproject.toml --config 'lint.per-file-ignores = {}' --select BLE001,S110,S112 --statistics src tests` reports `BLE001` 269, `S110` 34 and `S112` 11, "Found 314 errors", at 269 lines in 122 files: 247 lines in 105 files of `src/`, 22 lines in 17 files of `tests/`.
- A copy of `src/`, `tests/` and `pyproject.toml` in a scratch folder, with the table removed, gives `uv run ruff check --config pyproject.toml --add-noqa --select BLE001,S110,S112 src tests`: "Added 269 noqa directives". Then `uv run ruff check --config pyproject.toml src tests` gives "All checks passed!", and `uv run ruff format --check src tests` gives "2797 files already formatted".
- The reproduction of the issue holds. With the table, the stdin probe names `S110` only, and the `--extend-select=BLE001` run of `src/devops_cli/github/secrets.py` reports "All checks passed!". Without the table, the same stdin probe reports `S110` and `BLE001` and exits 1, and the same SARIF run with `--extend-select=BLE001` reports two results.
- `RUF100` reports a `# noqa` whose hit is gone: `x = 1  # noqa: BLE001` gives "Remove unused `noqa` directive", and `--fix` leaves `x = 1`. The hook `ruff-check` runs `ruff check --config pyproject.toml --fix` (`.pre-commit-config.yaml:94`).
- diff-cover 12.0.0 reads no `exclude_lines`: `grep -rn exclude_lines` over its package prints nothing, and its `[tool.diff_cover]` keys are the arguments of `diff_cover_tool.py`, which hold `exclude`, `include`, `fail-under`, `compare-branch` and `ignore-whitespace`, and no
  `exclude-lines`. A probe repository with `[tool.diff_cover] exclude_lines = ["z = 3", "return z"]` over one changed uncovered line reports "a.py (33.3%): Missing lines 6-7", the same as with no such key.
- Coverage 7.18.0 leaves the line and its block out with `exclude_also`. A probe module whose changed line is `except ValueError:  # noqa: BLE001`, whose handler no test enters, gives `uv run coverage report --fail-under=0 --format=total` 67 without the pattern and 100 with it, and diff-cover then reports "No lines with coverage information in this diff". `uv run coverage debug config` prints `exclude_also`.
- `uv run bandit -r src -t B110,B112 --severity-level low -f json` gives 28 B110 and 9 B112, so the skips of `.bandit` stay.
- The two stale entries: `uv run ruff check --config pyproject.toml --config 'lint.per-file-ignores = {}' --select BLE001,S110,S112 src/devops_cli/ai/review/pipeline.py` reports nothing, and `git ls-files src/devops_cli/k8s/informer.py` prints nothing.
- Unverified: the figure of the `Changed-Line Coverage` step before the change, because the plan run holds no coverage data of the tree. The exclusion makes the figure unnecessary, because the step counts no such line. The implement step confirms that the step of the pull request passes, and the `coverage-xml` artifact names any changed line that stays.
- The counts are a snapshot of `origin/main` at bd7d48524. The implement step measures them again after a rebase.

## Existing Tool Considered

Ruff (`https://github.com/astral-sh/ruff`), MIT, is in use, and the alternatives check of
2026-12-06 in the issue gives it as `in-use`. It writes the `# noqa` of each current hit with
`--add-noqa`, and `RUF100` reports one whose hit is gone, so no code is built and the change costs
0 tokens and 0 minutes to keep. Coverage 7.18.0 owns the exclusion of a line from the report, and
diff-cover 12.0.0 owns the changed-line figure; neither has a setting for a comment-only line, so
the change uses the exclusion of coverage, which both the report and the XML read.

The change deletes the 124-entry table and the comment above it, the `exclude_lines` list of
`[tool.diff_cover]` that no version reads, the sentences of `CONTRIBUTING.md` that name the table,
the clause of `docs/TESTING.md` that names it, and the paragraph of `.bandit` that names it.
