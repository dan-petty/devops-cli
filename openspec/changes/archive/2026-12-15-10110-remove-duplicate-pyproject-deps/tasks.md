# Tasks

## 1. Dependency cleanup (refactor)

- [x] 1.1 Remove parent-resolved duplicate pins from `pyproject.toml`, update `[tool.deptry.per_rule_ignores]`, run `uv lock`, and verify `deptry src` and `uv lock --check`.
  Verification: `$ uv lock --check && uv run --no-sync deptry src`
