# Proposal: #6410

## Why

A new Python minor needs hand edits (#6410). Custom managers of `.github/renovate.json` write the minor into workflow inputs, `pyproject.toml` and `DEFAULT_PYTHON_VERSION` of `src/`. A cap and a manual note hold the update. `Dockerfile`, `smoke.Dockerfile` and Python files under `src/` name the minor, so an update that changes no interface fails until a person edits them.

## What Changes

- `.python-version` and the `FROM` lines hold the Python version. The built-in `pyenv` and `dockerfile` managers of Renovate read them.
- `.github/renovate.json` has no custom manager, no `allowedVersions` of Python and no manual note. A Python minor still waits for an approval on the Dependency Dashboard.
- The workflows give setup-uv no `python-version`, so uv reads `.python-version`.
- The `Dockerfile` takes the minor from `.python-version`, and its copies match `python3.*`.
- `get_project_python_version` gives the Python floor of a project: its `requires-python`, else that of the installed devops-cli, else the interpreter. The review floor comes from it.
- The default container image is the slim image of the running Python. The `--image` options have no literal default, so their help, `docs/` and the MCP tool listing name no version.
- Deleted: `DEFAULT_PYTHON_VERSION`, `DEFAULT_ANALYSIS_PYTHON_FLOOR`, `DEFAULT_SANDBOX_IMAGE`, `DEFAULT_GATEWAY_TUNE_IMAGE`, the `--python-version` option of the type check, and the `python_version` row of `devops ci` with its guard in each command.

## Capabilities

### New Capabilities

- `python-version-source`: Where devops-cli takes a Python version.

### Modified Capabilities

- `release-concurrency-and-renovate`: No custom manager of devops-cli reads the Python minor.
- `ci-gate-rows`: The gate holds no `python_version` row.

## Impact

- A Python minor update changes `.python-version` and the `FROM` lines only.
- `[tool.mypy] python_version`, `[tool.ty.environment] python-version` and `requires-python` stay the lowest version that the project supports. A person raises them.
- The default image follows the interpreter that runs devops.
- `.python-version` names the minor only (`3.14`). uv takes the newest patch that the pinned uv knows, so a new patch needs no edit and no newer uv, and the file changes only at a new minor.
- The cap `<3.15.0` held a real block: `cel-expr-python` and `lupa` had no `cp315` wheel (#7291). The Dashboard approval is now the one hold.

This change fits one pull request.

## Feasibility

On the base, `git grep -nE 'DEFAULT_PYTHON_VERSION|python:3\.14-slim|python3\.14' -- src Dockerfile` lists the copies. A `podman build` of the changed `RUN` and `COPY --parents` lines on `python:3.14-slim-trixie` with uv 0.13.10 copied the package, its dist-info and the console script, and found the interpreter of `.python-version`. The test image `python:3.14-slim` in the MCP tool listing shows that a computed default in a command option would change a snapshot at each update.

## Existing Tool Considered

The `pyenv` and `dockerfile` managers of Renovate, uv with `.python-version`, and `packaging.specifiers.SpecifierSet`, which `pyproject.toml` already pins. The change deletes our custom managers and builds only the floor lookup and the image name.
