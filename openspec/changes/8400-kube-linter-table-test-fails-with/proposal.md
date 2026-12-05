# Proposal

## Why

`tests/output/test_output.py::test_the_kube_linter_table_names_each_check` fails when the shell sets `FORCE_COLOR=1` and `GITHUB_ACTIONS=true` (#8400). The trigger is `FORCE_COLOR`. No workflow, devcontainer file or Makefile on `main` sets it, so CI stays green. The test fails in a developer or agent shell that exports `FORCE_COLOR`, on the base of `main`. It passes when neither variable is set.

The cause is shared. Other tests of `tests/output` and `tests/commands` fail in the same shell for the same reason: `TERM=dumb` from `tests/conftest.py` and a forced terminal make Rich report 80 columns. This change fixes the one test that #8400 names. The other tests are out of scope, and a comment on #8400 lists them.

## What Changes

- `tests/output/test_output.py`: `test_the_kube_linter_table_names_each_check` builds its console with `rich.console.Console(file=buf, color_system=None, width=300, force_terminal=False)` instead of the shared `get_console`, so Rich never treats the in-memory buffer as a dumb terminal of 80 columns.
- The same test sets `FORCE_COLOR=1` and `GITHUB_ACTIONS=true` with `monkeypatch` before it builds the console. The test then proves the isolation on every run, in a shell that sets either variable and in a shell that sets neither.
- The test keeps both assertions, including `buf.getvalue() == snapshot`. The stored snapshot in `tests/output/__snapshots__/test_output.ambr` stays as it is, because the explicit console writes the same 537 characters.
- No product code changes. The change adds one requirement to the `console-output` capability: the kube-linter table renders at the width of the console that prints it, and the colour mode and the width of the shell do not reach it. The test holds that guarantee under `FORCE_COLOR=1` and `GITHUB_ACTIONS=true`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `console-output`: adds one requirement, "The kube-linter table renders at the width of its console".

## Impact

- `tests/output/test_output.py`: the test `test_the_kube_linter_table_names_each_check`.
- `openspec/changes/8400-kube-linter-table-test-fails-with/specs/console-output/spec.md`: the delta of one requirement.
- No `src/` code, no dependency, no manifest, no document and no snapshot file.

## Feasibility

- The cause is confirmed in the Rich source: `rich` 15.0.0, `Console.size` returns `ConsoleDimensions(80, 25)` when `is_dumb_terminal` is true, before it applies `_width`. `is_dumb_terminal` is `is_terminal and TERM in ("dumb", "unknown")`, and `tests/conftest.py:888` sets `TERM=dumb` for every test. A `Console` with `width=300` and no `force_terminal` therefore renders at 80 columns when `FORCE_COLOR` makes `is_terminal` true.
- Reproduced on the base of `origin/main`: `FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest tests/output/test_output.py::test_the_kube_linter_table_names_each_check -n0` reports `1 failed` at `tests/output/test_output.py:961`. The table is 80 columns wide, and it prints `[no-anti-affinity] object` on one line and `has 2 replicas but does not` on the next, so the asserted phrase is not in the text.
- The same command without the two variables reports `1 passed`.
- Each variable alone: `GITHUB_ACTIONS=true` reports `1 passed`, and `FORCE_COLOR=1` reports `1 failed`. `FORCE_COLOR` is the trigger through Rich; `GITHUB_ACTIONS` is the CI marker that the issue names, and the test pins it too.
- The planned console was tried under `FORCE_COLOR=1 GITHUB_ACTIONS=true TERM=dumb COLUMNS=250 NO_COLOR=1`: `Console(file=buf, color_system=None, width=300, force_terminal=False)` put `[no-anti-affinity] object has 2 replicas` on one line, 178 columns wide, and wrote 537 characters. The current `get_console(file=buf, color_system=None, width=300)` call writes the same 537 characters in a shell with neither variable, so the stored snapshot matches.
- A test that fails on the base with no shell variable cannot exist: the change edits no `src/` code, and `docs/TESTING.md`, section "Which change gets a test", says that an edit of tests only needs no failing case. The changed test fails on the base when the shell sets the two variables, and it fails if a later edit drops `force_terminal=False`, because the test sets both variables itself.

## Existing Tool Considered

Rich (`https://github.com/Textualize/rich`, MIT, version 15.0.0) covers the need, and the project already depends on it. `rich.console.Console` takes an explicit `width`, `color_system` and `force_terminal`, and writes to an in-memory buffer for direct assertions. The change adds no library and builds no code, so the cost is 0 tokens and no elapsed time. It deletes no internal code.
