# Tasks

## 1. The pin (documents)

- [x] 1.1 Delete the second `"scipy==1.18.1"` line of `pyproject.toml`.
  - Verification: `$ test "$(grep -c '"scipy==' pyproject.toml)" = 1 && uv lock --check && uv run deptry src`
- [x] 1.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8952-remove-the-duplicate-scipy-pin --strict`
