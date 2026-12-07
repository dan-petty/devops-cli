# Tasks

## 1. The helpers (behavior)

- [x] 1.1 Write the failing tests in `tests/config/test_metadata.py` and `tests/review/test_review_group_analysis.py`: the four specifiers give `3.13`, the distribution fallback, the interpreter fallback, `default_python_image` with a patched interpreter, and the review floor of a project on 3.13.
  - Verification: `$ uv run pytest tests/config/test_metadata.py tests/review/test_review_group_analysis.py -q`
- [x] 1.2 Add `python_minor_of`, `_default_metadata`, `get_python_floor` and `default_python_image`, and use them at each site of the issue. Delete `DEFAULT_ANALYSIS_PYTHON_FLOOR`.
  - Verification: `$ ! git grep -nE 'DEFAULT_PYTHON_VERSION|DEFAULT_ANALYSIS_PYTHON_FLOOR|"py314"|"3\.14"|">=3\.14"|\(3, 14\)|python:3\.14-slim' -- 'src/**/*.py'`
- [x] 1.3 Pass the `pyproject.toml` of the reviewed project from the group analysis stage.
  - Verification: `$ uv run pytest tests/review tests/ai/review -q`

## 2. Renovate and documents (documents)

- [x] 2.1 Remove the `defaults.py` pattern and the `DEFAULT_PYTHON_VERSION` text from `.github/renovate.json` and `docs/SDLC.md`, and drop the exception from the requirement.
  - Verification: `$ ! git grep -n DEFAULT_PYTHON_VERSION -- .github/renovate.json docs/SDLC.md && uv run pre-commit run renovate-config-validator --hook-stage manual --all-files`
- [x] 2.2 Validate the change artifacts and regenerate the documents.
  - Verification: `$ uv run devops docs generate && uv run devops openspec validate 6410-python-minor-from-package-metadata --strict`
