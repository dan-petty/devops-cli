# Proposal

## Why

The pre-commit hook `adr-path-history` runs at each commit (`always_run: true`) with `timeout 10`. Its module needs only git and a few helpers, but `devops_cli/docs/__init__.py` imports `devops_cli.docs.generator` at once, and the generator imports the whole CLI. Python runs that `__init__.py` before `devops_cli.docs.adr_path_history`, so the hook loads 1,013 modules. The module also imports the path collector (which loads the settings) and the ADR reader (which loads the roadmap inventory and the Valkey client) before it knows that a commit deletes a path.

Facts of 2026-12-10, from `python -X importtime -c "import devops_cli.docs.adr_path_history"`: `devops_cli.docs` 1.1 s (of which `devops_cli.docs.generator` 1.1 s), `devops_cli.roadmap.adr` 0.8 s, total 2.2 s on a quiet host, and 6.5 to 9.1 s at a load average of 20 to 25. At that load the hook failed with exit code 124 in 3 of 8 commits. Agents cannot use `--no-verify`, so each of them waited for the load to drop.

## What Changes

1. `devops_cli.docs` resolves the names of its `__all__` from the generator on first use (PEP 562 `__getattr__`), so importing a submodule of the package loads no generator.
2. `devops_cli.docs.adr_path_history` imports the path collector and the ADR reader inside the function, after the check that the change deletes a path. A commit that deletes no path loads neither.

After the change the import of the hook module loads 453 modules (before: 1,013), and the hook ends in 1.5 s at a load average of 6 (before: 2.7 s at a load average of 3).

## Capabilities

### Modified Capabilities

- `adr-records`: the hook `adr-path-history` imports no generator and no CLI.

## Impact

`from devops_cli.docs import DocGenerator` and the other six names still work. Nothing in `src` or `tests` uses them, and a test holds the names. No behavior of the check changes.

## Feasibility

Confirmed with `-X importtime` and `sys.modules` on main: the import loads `devops_cli.docs.generator` and `devops_cli.main`. The new tests fail on main.

## Existing Tool Considered

PEP 562 module `__getattr__` and function-level imports are standard Python. The lazy-import helper of the standard library `importlib.util.LazyLoader` needs more code for the same result.
