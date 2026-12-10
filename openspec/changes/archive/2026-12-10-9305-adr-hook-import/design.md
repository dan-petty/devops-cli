# Design

## Decisions

- **Lazy package exports.** `__getattr__` in `devops_cli/docs/__init__.py` loads `devops_cli.docs.generator` for a name of `__all__`. The `TYPE_CHECKING` block keeps the names for mypy and for editors.
- **Late imports in the hook.** The path collector and the ADR reader load after the check for a deleted path. Most commits delete no path, so they skip about 0.8 s of import work and the load of the Valkey client.
- **The settings stay on the early path.** The first call of `run_subprocess` (the git calls of the hook) loads the settings, so the early-exit test does not watch them. The import test does.

## Rejected alternatives

- **Replace `run_subprocess` with `subprocess` in the hook.** The project runs each subprocess through `run_subprocess`, and a second path would skip its policy.
- **Move the hook module out of `devops_cli.docs`.** It renames a module that the pre-commit entry, the tests and ADR text name. The lazy package fixes the cause for each submodule of the package.
- **A longer timeout.** It hides the cost and still fails at a higher load.
