# pr-title-labels delta

## ADDED Requirements

### Requirement: Release title CLI runs with Python stdlib only
`devops_cli.github.release_title.main()` SHALL accept `--config` defaulting to `release-please-config.json`, import no third-party packages so it runs under `python -S` with `PYTHONPATH=src`, exit 1 on hidden types with runtime code, and exit 0 printing the release decision on releasable types.

#### Scenario: Release title runs under python -S without a virtual environment
- **WHEN** `uv run pytest tests/github/test_release_title.py` runs `python -S -m devops_cli.github.release_title` with `PYTHONPATH=src`
- **THEN** `--help` lists `--config` and `release-please-config.json`, hidden types exit 1 without `ModuleNotFoundError`, and releasable types exit 0 printing the release decision
