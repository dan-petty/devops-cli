# Proposal: #11517

## Why
Six tool manuals of the knowledge base give an old Python version, old version floors, a program that does not exist or a setting that this repository does not have (#11517). The review agents read these manuals, so an agent can give wrong advice or run a command that fails. The task job of the Service found the lines in the audit #11343.

## What Changes
- `kustomize.md` names the program `kube-linter`.
- `docker.md` names `.python-version` for the Python version. For each external base image of a `Dockerfile` it asks for a version tag and a digest.
- `bandit.md` names the commands that read `[bandit]` in `.bandit`, and `requires-python` for the Python version.
- The corrected lines of `ruff_mypy_pytest.md`, `actionlint.md` and `fastapi_uvicorn.md` name `pyproject.toml` and copy no version.
- `tests/docs/test_docs_tool_manual_values.py` reads the manuals and fails when an old form returns.

The change edits documents and tests, so it has no spec delta.

## Capabilities
None. The front matter, the loader and the matching of the manuals stay as they are.

## Impact
A review agent reads the current value or command in each corrected line. The change fits one pull request.

## Feasibility
Each claim was run in the devcontainer on 2026-12-25.

- `bandit -r src/devops_cli/security` reports 7 findings of B404. With `--ini .bandit` it reports 0, so only the second form reads the file.
- `pyproject.toml` has no table `[tool.bandit]`, and `.bandit` has the section `[bandit]`.
- `requires-python` is `>=3.15`, and `.python-version` is `3.15`.
- `pyproject.toml` pins `fastapi`, `uvicorn` and `pydantic` with `==`.
- `BIN_KUBELINTER` in `src/devops_cli/config/commands.py` is `kube-linter`.
- The front matter of `kubelinter_polaris_pluto.md` has the tags `kube-linter` and `kubelinter`.

## Existing Tool Considered
No open tool compares the prose of a manual with the files of a repository. The change writes no product code. `rumdl` checks the form of the Markdown files.
