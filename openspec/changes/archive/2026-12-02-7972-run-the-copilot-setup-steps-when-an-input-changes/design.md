# Design

## Decisions
- **Include all ten setup inputs in both `push.paths` and `pull_request.paths`**: Include both fast-moving lock files (`uv.lock`, `package-lock.json`) and action/config files (`.github/actions/setup-toolchain/**`, `pyproject.toml`, `.node-version`, `package.json`, `.pre-commit-config.yaml`) because a change to any of them can break `uv sync --locked`, `setup-node`, `npm ci`, or `pre-commit install`.
- **Keep input records as inline comments directly above each path entry**: Placing each step reference and trigger reason beside the path inside `.github/workflows/copilot-setup-steps.yml` avoids a separate document that could drift out of sync.
- **Verify via `actionlint`, `zizmor`, and `docs`**: Per `docs/TESTING.md`, workflow-only edits are validated by workflow policy tools rather than tests reading committed workflow files.

## Rejected alternatives
- **Excluding lock files (`uv.lock`, `package-lock.json`) from `paths` filters**: Rejected because lock-file edits directly govern `uv sync --locked` and `npm ci --ignore-scripts` and would skip pre-merge validation.
- **Documenting omitted inputs in a separate Markdown file**: Rejected because omitting inputs still leaves setup breaks untested before merge, and separate documentation can drift from the workflow.
