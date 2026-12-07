# Tasks

## 1. The gate (behavior)

- [x] 1.1 Write the failing tests in `tests/roadmap/references/test_reference_step.py`: each of `NEWS`, `README`, `CHANGELOG`, `LICENSE`, `AUTHORS`, `COPYING`, `NOTICE` and `docs/NEWS` costs no read, and `Dockerfile`, `README.c`, `HISTORY`, `TODO`, `configure` and `Jenkinsfile` stay code hits.
  - Verification: `$ uv run pytest tests/roadmap/references/test_reference_step.py -q`
- [x] 1.2 Read `identify.tags_from_filename` in `_is_code` for a path with no suffix, and declare `identify==2.6.20` in `pyproject.toml` and `uv.lock`.
  - Verification: `$ uv run pytest tests/roadmap/references -q && uv lock --check && uv run pre-commit run deptry --hook-stage manual --all-files`

## 2. The documents (documents)

- [x] 2.1 State the rule in `docs/roadmap/alternatives.md` and validate the change artifacts.
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 6588-suffixless-prose-not-code --strict`
