## MODIFIED Requirements

### Requirement: python-ulid is pinned and mapped
The project MUST declare `python-ulid` with an exact `==` pin in `pyproject.toml`, map `"python-ulid" = "ulid"` in `[tool.deptry] package_module_name_map`, and record it in `uv.lock`.

#### Scenario: Lockfile and dependency check
- **WHEN** `uv run pre-commit run uv-lock-check --hook-stage manual --all-files && uv run pre-commit run deptry --hook-stage manual --all-files` runs
- **THEN** both `lockfile` and `deps` pass with no missing or unused dependency
