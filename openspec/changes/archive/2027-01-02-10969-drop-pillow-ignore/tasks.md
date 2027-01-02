# Tasks

## 1. Ignore entry

- [x] 1.1 Remove the entry of GHSA-rr9w-vmjp-9cg9 from `ignore-until-fixed` in `[tool.uv.audit]` of `pyproject.toml`.
  - Verification: `$ uv run python -c "import tomllib; a = tomllib.load(open('pyproject.toml', 'rb'))['tool']['uv']['audit']; assert a == {'ignore-until-fixed': []}, a"`
- [x] 1.2 Run the audit hook without the entry.
  - Verification: `$ uv run pre-commit run uv-audit --hook-stage manual --all-files`
