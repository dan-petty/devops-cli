# Design

## Context

See `proposal.md` for the motivation. The test builds its console at `tests/output/test_output.py:957` with `get_console(file=buf, color_system=None, width=300)`. `get_console` (`src/devops_cli/output/console.py:104`) passes `width` to `rich.console.Console` and leaves `force_terminal` at `None`.

Two settings of the test run meet at that console:

- `tests/conftest.py:888` sets `TERM=dumb` for every test, and `tests/conftest.py:895` sets `typer.rich_utils.FORCE_TERMINAL = False`. The second value belongs to Typer's help console and does not reach a `rich.console.Console` that the test builds itself.
- A shell that sets `FORCE_COLOR` makes `rich.console.Console.is_terminal` true. With `TERM=dumb`, `is_dumb_terminal` is then true, and `Console.size` returns `ConsoleDimensions(80, 25)` before it reads `_width`, because `_height` is `None`. The table wraps at 80 columns and the asserted phrase breaks across two lines.

## Goals / Non-Goals

**Goals:**

- The test passes in a shell that sets `FORCE_COLOR=1` and `GITHUB_ACTIONS=true`, and in a shell that sets neither.
- The test fails if a later edit drops the isolation, in any shell.
- The stored snapshot stays unchanged.

**Non-Goals:**

- Change `get_console` or any other code under `src/`.
- Change `_TERMINAL_ENV` or the terminal pins of `tests/conftest.py` for every test.
- Change the table, the message or the assertions of the test.
- Fix the other tests that fail under `FORCE_COLOR`. They share the cause and need a source fix for every test, which is a separate change. The comment on #8400 names them.

## Decisions

- **Build the console in the test with `rich.console.Console(file=buf, color_system=None, width=300, force_terminal=False)`.** `force_terminal=False` makes `is_terminal` false, so `is_dumb_terminal` is false and `Console.size` applies `_width` (300). The console no longer reads the colour or the terminal of the shell. The test imports `Console` inside the function, as the other tests of the file do (`tests/output/test_output.py:869`, `:922`).
- **Set `FORCE_COLOR=1` and `GITHUB_ACTIONS=true` with `monkeypatch` before the console is built.** The test states the two inputs that broke it, and `monkeypatch` restores them after the test. The test then fails in any shell if the console construction loses `force_terminal=False`.
- **Keep both assertions and the stored snapshot.** The explicit console writes the same 537 characters as the current call in a shell with neither variable, so `buf.getvalue() == snapshot` holds and `tests/output/__snapshots__/test_output.ambr` does not change.
- **Record the guarantee in the `console-output` capability.** The capability owns the console output of the CLI, and its spec holds no requirement about the width of the kube-linter table. The delta adds one requirement and the scenario that the test asserts.

## Risks / Trade-offs

- The direct `Console` does not get the shared theme that `get_console` passes (`theme=_output_theme()`, `highlight=False`). The table cells hold literal styles, `color_system=None` writes no style, and the probe wrote the same 537 characters. → The snapshot assertion fails if the text differs.
- A later edit can drop `force_terminal=False` and the test then fails. That is the purpose of the guard, and the failure names the missing isolation.

## Open Questions

None.

## Rejected alternatives

- **Pin `FORCE_COLOR` and `GITHUB_ACTIONS` in `_TERMINAL_ENV` of `tests/conftest.py` (`tests/conftest.py:888`).** A global pin hides the condition from every test, and no test shows that the table test is independent of it. The issue asks for a guard that sets both variables, so the change leaves `_TERMINAL_ENV` as it is. A pin for every test is the likely fix for the other failing tests, and it belongs to a separate change.
- **Set a fixed `COLUMNS`.** The console already gets `width=300`, and `Console.size` applies `_width` once the terminal is not dumb, so `COLUMNS` adds a second input that cannot change the result. A probe with `COLUMNS=250` under the two variables wrote the same 537 characters.
- **Change `get_console` in `src/devops_cli/output/console.py:104`.** The issue reports no product defect, and the helper serves every caller. `AGENTS.md` rule 2 also forbids product code that detects tests. The console helper keeps its behaviour.
- **Pass `height` with the width, such as `Console(..., width=300, height=25)`.** `Console.size` returns `_width` when both `_width` and `_height` are set, so this passes, but the height is a value that the table does not use. `force_terminal=False` states the fact that the buffer is not a terminal, and it also keeps Rich from reading the terminal state of the shell.
- **Leave the requirement out and set `skip_specs: true`.** The `console-output` spec (`openspec/specs/console-output/spec.md`) holds no requirement about the kube-linter table, so the guarantee that the table reads the width of its console would stay in one test and in no spec. The delta states it once.
- **Shorten the asserted phrase at `tests/output/test_output.py:961`.** The acceptance criterion requires `[no-anti-affinity] object has 2 replicas` in the table text. A shorter phrase hides the wrap that the issue reports.
