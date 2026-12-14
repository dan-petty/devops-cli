# Design

## Decisions

- Start the child with `sys.executable -P -m devops_cli.entry`, through `CONST_DEVOPS_CLI_ENTRY_MODULE`. The four other starts of devops in `src` do the same: `commands/telemetry.py`, `ai/mcp/dispatcher.py`, `ai/agent_audit/filing.py` and `github/onboard/service_rows.py`. The console script `devops` runs `devops_cli.entry:main` too.
- Keep `-P`. The child runs in a clone of the reviewed repository (`cwd=clone_dir`). Without `-P`, Python puts that folder first on `sys.path`, and a module of the clone can take the place of a dependency.
- The test runs the argv that `execute_due_review` gives its runner, with `--help` after `review run`, in a fresh interpreter in the given working folder. The folder holds a `typer.py` that exits on import. So the test fails when the module is wrong and when the clone gets on `sys.path`.

## Rejected alternatives

- Add `src/devops_cli/__main__.py`. Then `python -m devops_cli` runs, but the child still has no `-P`: in a folder with a planted `typer.py`, `python -m devops_cli.entry` without `-P` imported that file.
- Start the `devops` console script from `PATH`. The child can then run another installation than the interpreter of the parent. The four other starts of devops in `src` also use `sys.executable`.
