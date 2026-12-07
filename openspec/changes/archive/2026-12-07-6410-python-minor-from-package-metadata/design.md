# Design

## Decisions

### The lowest bound names the minor

A specifier can hold an upper bound, such as `<4`. `python_minor_of` takes the lowest of the `>=`, `~=`, `==`, `===` and `>` bounds, and gives None for a text with none, so the next source answers.

### The interpreter is read at call time

`_default_metadata()` and `default_python_image()` read `sys.version_info` when they run, so a patched value shows in a test and no import freezes a minor. `DEFAULT_GATEWAY_TUNE_IMAGE` and `DEFAULT_SANDBOX_IMAGE` are built at import, which holds the interpreter of that process, as the old literal held the minor of the project.

### The review floor follows the reviewed project

`default_environment_facts` takes `project_file`, the `pyproject.toml` of the reviewed project. The group analysis of a review passes `find_repo_root(target_dir) / "pyproject.toml"`. A caller with no file gets the minor of devops-cli.

### Renovate keeps the pyproject.toml pattern

The `python[_-]version` pattern of `pyproject.toml` stays (`[tool.mypy] python_version`). The `defaults.py` pattern matched nothing after #8578 and goes.

## Rejected alternatives

- Keep the literals. Rejected: a new minor then needs a hand edit of each copy.
- `sys.version_info` only, also for the review floor. Rejected: it ignores the floor that the reviewed project declares.
- A named constant for the minor. Rejected: it is a copy of `requires-python`.
