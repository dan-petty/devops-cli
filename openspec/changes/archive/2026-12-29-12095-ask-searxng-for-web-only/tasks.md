# Tasks

## 1. behavior: the provider asks for one category

- [x] 1.1 Change the test of the request in `tests/ai/test_web_search_searxng.py` to `categories=general`, and see it fail with the old value.
  Verification: `uv run pytest -n 3 tests/ai/test_web_search_searxng.py`
- [x] 1.2 Replace `DEFAULT_SEARXNG_CATEGORIES` with `DEFAULT_SEARXNG_CATEGORY` (`general`) in `src/devops_cli/config/defaults.py` and `src/devops_cli/ai/web_search.py`.
  Verification: `uv run pytest -n 3 tests/ai/test_web_search_searxng.py tests/ai/test_web_search.py`

## 2. behavior: the check sends four rows

- [x] 2.1 Change the tests of `devops k8s searxng-check` to four rows, and see the test of the requests fail with the old code.
  Verification: `uv run pytest -n 3 tests/commands/k8s/test_k8s_searxng_check.py tests/k8s/test_searxng_check.py`
- [x] 2.2 Send one row for the category of the provider in `src/devops_cli/k8s/searxng_check.py`, and delete the verdict `reply` and the parameter `need_web_hit`, which only that verdict made necessary.
  Verification: `uv run pytest -n 3 tests/commands/k8s/test_k8s_searxng_check.py tests/k8s/test_searxng_check.py`

- [x] 2.3 Add a test in `tests/ai/test_web_search.py`: a refusal of the web engine of SearXNG gives the hits of the next provider.
  Verification: `uv run pytest -n 3 tests/ai/test_web_search.py`

## 3. documents

- [x] 3.1 Correct the engines, the category and the number of rows in `docs/CLUSTER.md`, and the help text of the command.
  Verification: `uv run devops docs check`

## Workflow follow-up

- Pending an agent: when the release is in the cluster, read `devops_cli_web_searches_total` by `backend` and `result` for 24 hours, and the hits of the next 3 alternatives runs. Post both on #12095.
