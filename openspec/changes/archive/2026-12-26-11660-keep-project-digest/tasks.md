# Tasks

## 1. The kept digest (code)

- [x] 1.1 Add tests to `tests/roadmap/test_brain_service.py` and `tests/ai/test_project_digest.py`: a second process, a new commit, a new release, a changed file, a damaged file, a checkout that moves, a folder that cannot be written and the number of kept files. See them fail
  - Verification: `$ uv run pytest -n 0 --no-cov tests/roadmap/test_brain_service.py tests/ai/test_project_digest.py`
- [x] 1.2 Add the key, the read and the write to `src/devops_cli/ai/project_digest.py`, and use them in `_cached_digest` of `src/devops_cli/roadmap/brain_service.py`
  - Verification: `$ uv run pytest -n 2 --no-cov tests/roadmap/test_brain_service.py tests/ai/test_project_digest.py`
- [x] 1.3 Remove the temporary file of a write that fails in `src/devops_cli/output/file_writer.py`
  - Verification: `$ uv run pytest -n 0 --no-cov tests/output/test_output.py`

## 2. Measurement (code)

- [x] 2.1 Time the first and the second search with an empty cache folder, for the pull request
  - Verification: `$ XDG_CACHE_HOME=$(mktemp -d) uv run devops brain search "roadmap.brain.url" --repo dan-petty/devops-cli --json`
