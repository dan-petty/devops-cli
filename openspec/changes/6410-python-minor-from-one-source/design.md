# Design

## Decisions

- Delete both custom managers. The workflow inputs go, and the minor of the type checkers is the lowest supported version, as `requires-python` is, which Renovate does not update.
- A command option takes `None` and resolves the image when it runs. A computed literal default would put the version of the interpreter into `docs/` and the MCP snapshot (`tests/ai/mcp/__snapshots__`).
- `get_project_python_version` reads the lowest `>=` or `~=` bound with `packaging`.

## Rejected alternatives

- Keep the custom manager of `pyproject.toml`. It moves the version that mypy checks above `requires-python`, so the check of the lowest supported version stops.
- Compute the option default at import, as the first design of #6410 did. Its proof, an unchanged `docs/MCP_TOOLS.md`, holds only until the first update.
- Give setup-uv the minor that a step reads from `.python-version`. uv reads the file with no step (`.github/actions/setup-toolchain/action.yml`).
- Name `/usr/bin/python3` in the `Dockerfile`. It follows the default of the devtools image, and not `.python-version`.
