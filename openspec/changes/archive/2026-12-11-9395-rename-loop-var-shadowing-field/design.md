# Design

## Decisions

Rename the loop variable `field` to `field_name` in `DataConfig._rebase_child_paths_if_custom_dir` in `src/devops_cli/config/settings.py`. The name `field_name` matches the parameter naming convention already used in `src/devops_cli/config/settings.py:3210`.

## Rejected alternatives

- Suppress `F402` with `# noqa: F402` or a `per-file-ignores` entry in `pyproject.toml`: rejected because `src/devops_cli/config/settings.py:17` imports `field` for `src/devops_cli/config/settings.py:3323`, and renaming the local loop variable fixes the shadowing at its source without weakening lint rules.
- Remove `field` from `from dataclasses import dataclass, field` at `src/devops_cli/config/settings.py:17`: rejected because `src/devops_cli/config/settings.py:3323` calls `field(default_factory=dict)`.
